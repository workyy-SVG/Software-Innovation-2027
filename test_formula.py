import importlib.util
import unittest
from xml.etree import ElementTree as ET

from evaluate_formula import tokens
from formula_ocr import render, traces, visible


class FormulaTests(unittest.TestCase):
    def test_history(self):
        def ops(text):
            return [e['type'] for e in visible([{'type': x} for x in text.split()])]
        self.assertEqual(ops('pen erase clear undo'), ['pen', 'erase'])
        self.assertEqual(ops('pen clear undo redo'), [])
        self.assertEqual(ops('pen erase undo pen redo'), ['pen', 'pen'])

    def test_tokens(self):
        self.assertEqual(tokens(r'\frac { x } { 2 }'), tokens(r'\frac{x}{2}'))
        self.assertNotEqual(tokens(r'\sin x'), tokens(r'\sinx'))
        self.assertNotEqual(tokens('X'), tokens('x'))

    def test_no_label_input(self):
        xml = ET.fromstring('<ink xmlns="urn:ink"><annotation>secret</annotation>'
                            '<trace>1 2 0,3 4 8</trace></ink>')
        self.assertEqual(traces(xml), [{'type':'pen', 'points':[{'x':1,'y':2},{'x':3,'y':4}]}])

    @unittest.skipUnless(importlib.util.find_spec('PIL'), 'requires formula environment')
    def test_render(self):
        stroke = dict(type='pen', points=[dict(x=2,y=0),dict(x=30,y=10)])
        self.assertEqual(render([stroke]).getextrema(), (0,255))
        for actions in ([], [stroke,dict(stroke,type='erase')], [stroke,dict(type='clear')],
                        [dict(type='pen',points=[dict(x=float('nan'),y=1)])]):
            with self.assertRaises(ValueError):
                render(actions)
