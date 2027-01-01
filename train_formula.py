"""Fine-tune the verified Pix2Text-MFR weights on local MathWriting strokes."""

import argparse
import json
import random
from pathlib import Path

import numpy as np
import onnx
import torch
from PIL import Image
from tokenizers import Tokenizer
from torch import nn
from transformers import DeiTConfig, DeiTModel, TrOCRConfig, TrOCRForCausalLM

from evaluate_formula import tokens
from latex_decode import analyze, benchmark, candidates, canonical
from formula_ocr import MODEL, Recognizer, verify


def weights(part):
    graph = onnx.load(MODEL / f"{part}_model.onnx").graph
    # ONNX export transposes dense weights and replaces their parameter names.
    names = {
        n.input[1]: n.name.strip("/").removesuffix("/MatMul").replace("/", ".")
        + ".weight"
        for n in graph.node
        if n.op_type == "MatMul" and n.input[1].startswith("onnx::")
    }
    result = {}
    for tensor in graph.initializer:
        value = onnx.numpy_helper.to_array(tensor)
        key = tensor.name
        if key in names:
            value = value.T
            key = names[key].replace("decoder.decoder.", "decoder.model.decoder.")
        result[key.removeprefix("decoder.")] = torch.from_numpy(value.copy())
    return result


class FormulaModel(nn.Module):
    def __init__(self):
        super().__init__()
        verify()
        self.encoder = DeiTModel(
            DeiTConfig(
                image_size=384,
                hidden_size=384,
                num_attention_heads=6,
                intermediate_size=1536,
                num_hidden_layers=12,
            ),
            add_pooling_layer=False,
        )
        self.decoder = TrOCRForCausalLM(
            TrOCRConfig(
                d_model=256,
                decoder_layers=6,
                decoder_attention_heads=8,
                decoder_ffn_dim=1024,
                cross_attention_hidden_size=384,
                vocab_size=1200,
                tie_word_embeddings=False,
                max_position_embeddings=512,
                scale_embedding=True,
                activation_function="relu",
                use_cache=False,
                dropout=0.05,
                attention_dropout=0.0,
            )
        )
        self.encoder.load_state_dict(weights("encoder"))
        self.decoder.load_state_dict(weights("decoder"))

    def encode(self, pixels):
        return self.encoder(pixels).last_hidden_state

    def decode(self, hidden, ids):
        return self.decoder(
            input_ids=ids, encoder_hidden_states=hidden, use_cache=False
        ).logits


@torch.no_grad()
def check_conversion(model):
    original = Recognizer()
    x = torch.rand(1, 3, 384, 384, device="cuda") * 2 - 1
    ids = torch.tensor([[2, 64, 277, 262, 282]], device="cuda")
    (ref,) = original.encoder.run(None, {"pixel_values": x.cpu().numpy()})
    (logits,) = original.decoder.run(
        None, {"encoder_hidden_states": ref, "input_ids": ids.cpu().numpy()}
    )
    h = model.eval().encode(x)
    for a, b in [(h, ref), (model.decode(h, ids), logits)]:
        print("max error", np.abs(a.cpu().numpy() - b).max(), flush=True)
        np.testing.assert_allclose(a.cpu().numpy(), b, atol=0.002, rtol=0.001)


class Samples:
    def __init__(self, split, size, tokenizer, offset=0):
        self.rows = []
        for i in range(offset, offset + size):
            path = MODEL / split / f"{i:06}"
            name, label = json.loads(path.with_suffix(".json").read_text())
            ids = tokenizer.encode(label, add_special_tokens=False).ids
            if split == "train" and len(ids) > 126:
                continue
            with Image.open(path.with_suffix(".png")) as im:
                pixels = torch.from_numpy(np.array(im))
            self.rows.append((pixels, torch.tensor([2] + ids + [2]), label, name))
        print(split, len(self.rows), flush=True)

    def batches(self, size, shuffle=False, extra=()):
        order = list(range(len(self.rows)))
        if shuffle:
            order.extend(extra)
            random.shuffle(order)
        for start in range(0, len(order), size):
            rows = [self.rows[i] for i in order[start : start + size]]
            x, y, labels, _ = zip(*rows)
            x = torch.stack(x).cuda().float() / 127.5 - 1
            y = nn.utils.rnn.pad_sequence(y, batch_first=True, padding_value=0)
            yield x[:, None].expand(-1, 3, -1, -1), y.cuda(), labels


def complex_formula(label):
    seq = tokens(label)
    structures = {r"\frac", r"\sqrt", "^", "_"}
    return (
        len(seq) >= 25
        or sum(t in structures for t in seq) >= 3
        or bool(set(seq) & {r"\int", r"\iint", r"\sum", r"\prod", r"\lim", r"\begin"})
    )


def augment(x):
    # Work on one channel and transform the ink against a white background.
    ink = 1 - x[:, :1]
    params = torch.rand(len(x), 7, device=x.device)
    scale = 1.02 + 0.07 * params[:, 0]
    shear = (params[:, 1] - 0.5) * 0.09
    angle = (params[:, 2] - 0.5) * 0.045
    dx, dy = (params[:, 3:5] - 0.5).T * 0.034
    matrix = torch.stack([scale, shear - angle, dx, angle, scale, dy], 1).view(-1, 2, 3)
    grid = nn.functional.affine_grid(matrix, ink.shape, align_corners=False)
    warped = nn.functional.grid_sample(ink, grid, align_corners=False)
    thicker = nn.functional.max_pool2d(warped, 3, 1, 1)
    warped = warped.lerp(thicker, 0.38 * params[:, 5, None, None, None])
    out = torch.where(params[:, 6, None, None, None] < 0.65, warped, ink)
    return (1 - out).expand_as(x)


def loss(model, x, y):
    with torch.autocast("cuda", dtype=torch.bfloat16):
        logits = model.decode(model.encode(x), y[:, :-1])
        return nn.functional.cross_entropy(
            logits.transpose(1, 2), y[:, 1:], ignore_index=0
        )


@torch.no_grad()
def validate(model, valid):
    model.eval()
    total, count = 0, 0
    for x, y, _ in valid.batches(16):
        n = (y[:, 1:] != 0).sum().item()
        total += loss(model, x, y).item() * n
        count += n
    return total / count


@torch.no_grad()
def predict(model, x, tokenizer, limit=128):
    hidden = model.eval().encode(x)
    ids = torch.full((len(x), 1), 2, device=x.device)
    finished = torch.zeros(len(x), dtype=torch.bool, device=x.device)
    for _ in range(limit):
        token = model.decode(hidden, ids)[:, -1].argmax(-1)
        ids = torch.cat([ids, token[:, None]], dim=1)
        finished |= token == 2
        if finished.all():
            break
    return [
        tokenizer.decode(row[: row.index(2)]).strip() if 2 in row else ""
        for row in ids[:, 1:].tolist()
    ]


def score(model, dataset, tokenizer):
    correct = empty = difficult = hard_correct = 0
    for x, _, labels in dataset.batches(16):
        for text, ref in zip(predict(model, x, tokenizer), labels):
            match = tokens(text) == tokens(ref)
            correct += match
            if complex_formula(ref):
                difficult += 1
                hard_correct += match
            empty += not text
    print("complex", hard_correct, "/", difficult)
    print("exact", correct, "/", len(dataset.rows), "empty", empty, flush=True)


def train(model, data, valid, epochs, batch, checkpoint, expanded=False, resume=False):
    hard = (
        [i for i, row in enumerate(data.rows) if complex_formula(row[2])]
        if expanded
        else []
    )
    repeats = min(len(hard), len(data.rows) // 6)
    print("complex", len(hard), "extra per epoch", repeats, flush=True)
    rates = [1.2e-5, 6e-6] if expanded else [2e-5, 1e-5]
    optimizer = torch.optim.AdamW(
        [
            dict(params=model.encoder.parameters(), lr=2e-5),
            dict(params=model.decoder.parameters(), lr=1e-5),
        ],
        fused=True,
    )
    schedule = torch.optim.lr_scheduler.OneCycleLR(
        optimizer,
        max_lr=rates,
        epochs=epochs,
        pct_start=0.08,
        steps_per_epoch=(len(data.rows) + repeats + batch - 1) // batch,
        cycle_momentum=False,
    )
    best = validate(model, valid)
    print("initial validation loss", best, flush=True)
    improved = False
    recovery = checkpoint.with_suffix(".resume.pt")
    first_epoch = skip = 0
    config = (epochs, batch, len(data.rows), repeats, expanded)
    if resume:
        state = torch.load(recovery, weights_only=True, map_location="cpu")
        if state["config"] != config:
            raise ValueError("Resume settings differ")
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        schedule.load_state_dict(state["schedule"])
        first_epoch, skip = state["position"]
        best, improved = state["best"], state["improved"]
        random.setstate(state["order"])
        torch.cuda.set_rng_state(state["cuda"])
        print("resuming", first_epoch + 1, skip, flush=True)
        del state
    for epoch in range(first_epoch, epochs):
        order_state = random.getstate()
        model.train()
        for step, (x, y, _) in enumerate(
            data.batches(batch, True, random.sample(hard, repeats))
        ):
            if epoch == first_epoch and step < skip:
                continue
            if expanded:
                x = augment(x)
            optimizer.zero_grad(set_to_none=True)
            value = loss(model, x, y)
            value.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            schedule.step()
            if expanded and (step + 1) % 250 == 0:
                tmp = recovery.with_suffix(".tmp")
                torch.save(
                    dict(
                        config=config,
                        model=model.state_dict(),
                        optimizer=optimizer.state_dict(),
                        schedule=schedule.state_dict(),
                        position=(epoch, step + 1),
                        best=best,
                        improved=improved,
                        order=order_state,
                        cuda=torch.cuda.get_rng_state(),
                    ),
                    tmp,
                )
                tmp.replace(recovery)
            if step % 100 == 0:
                print(epoch + 1, step, "loss", value.item(), flush=True)
        current = validate(model, valid)
        print("epoch", epoch + 1, "validation loss", current, flush=True)
        if current < best:
            best = current
            improved = True
            tmp = checkpoint.with_suffix(".tmp")
            torch.save(model.state_dict(), tmp)
            tmp.replace(checkpoint)
    if not improved:
        raise RuntimeError("Validation loss did not improve")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "train", "score", "read", "analyze"])
    parser.add_argument("--count", type=int, default=12000)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--expanded", action="store_true")
    parser.add_argument("--extended", action="store_true")
    parser.add_argument("--beam", action="store_true")
    args = parser.parse_args()
    if args.extended and args.expanded:
        parser.error("Choose one checkpoint series")
    torch.set_num_threads(4)
    torch.manual_seed(42)
    random.seed(42)
    print(torch.cuda.get_device_name(), flush=True)
    model = FormulaModel().cuda()
    check_conversion(model)
    if args.mode == "check":
        return
    checkpoint = MODEL / "mathwriting.pt"
    if args.expanded:
        model.load_state_dict(
            torch.load(checkpoint, weights_only=True, map_location="cpu")
        )
        checkpoint = MODEL / "mathwriting-expanded.pt"
    if args.extended:
        model.load_state_dict(
            torch.load(
                MODEL / "mathwriting-expanded.pt", weights_only=True, map_location="cpu"
            )
        )
        checkpoint = MODEL / "mathwriting-extended.pt"
    tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
    if args.mode == "analyze":
        if not args.extended:
            parser.error("Use --extended to analyze the prior expanded model")
        valid = Samples("valid", 512, tokenizer)
        print(
            analyze(
                (ref, pred)
                for x, _, labels in valid.batches(16)
                for ref, pred in zip(labels, predict(model, x, tokenizer), strict=True)
            )
        )
        return
    if args.mode == "train":
        if min(args.count, args.batch, args.epochs) < 1:
            parser.error("count, batch and epochs must be positive")
        data = Samples("train", args.count, tokenizer)
        valid = Samples(
            "valid", 512 if args.expanded or args.extended else 256, tokenizer
        )
        train(
            model,
            data,
            valid,
            args.epochs,
            args.batch,
            checkpoint,
            args.expanded or args.extended,
            args.resume,
        )
        return
    if args.mode == "score" and args.extended:
        test = Samples("test", 1000, tokenizer, offset=1100)
        for label in ("expanded", "extended"):
            if label == "extended":
                model.load_state_dict(
                    torch.load(checkpoint, weights_only=True, map_location="cpu")
                )
            print(label, flush=True)
            benchmark(model, test, tokenizer, predict, complex_formula)
        return
    if args.mode == "score":
        test = (
            Samples("test", 1000, tokenizer, offset=100)
            if args.expanded
            else Samples("test", 100, tokenizer)
        )
        score(model, test, tokenizer)
    model.load_state_dict(torch.load(checkpoint, weights_only=True, map_location="cpu"))
    if args.mode == "score":
        score(model, test, tokenizer)
    else:
        from formula_ocr import render, traces, ET

        if not args.source:
            parser.error("read requires --source")
        if args.source.suffix.lower() == ".inkml":
            image = render(traces(ET.parse(args.source).getroot()), mathwriting=True)
        else:
            raw = json.loads(args.source.read_text(encoding="utf-8"))
            image = render(raw.get("attempt", raw)["actions"])
        image = image.resize((384, 384), Image.Resampling.BICUBIC)
        x = torch.tensor(np.array(image), device="cuda").float() / 127.5 - 1
        pixels = x[None, None].expand(1, 3, -1, -1)
        if args.beam:
            group = candidates(model, pixels, tokenizer)[0]
            print(
                json.dumps(
                    [{"latex": t, "normalized": " ".join(canonical(t))} for t in group]
                )
            )
        else:
            print(predict(model, pixels, tokenizer)[0])


if __name__ == "__main__":
    main()
