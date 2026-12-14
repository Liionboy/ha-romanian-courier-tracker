import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'custom_components/romanian_courier_tracker'))
from tracking import parse, PublicError


class PublicForms(unittest.TestCase):
    def test_cargus_negative(self):
        self.assertEqual(parse('Cargus','INVALID-TEST',200,'<div class="not-found-response">Parcel not found</div>'),'not_found')

    def test_cargus_scope(self):
        html = '<p>Delivered</p><div class="trk-title">AWB: 123456</div><div class="trk-status-container"><img><span>In transit</span></div>'
        self.assertEqual(parse('Cargus','123456',200,html),'in_transit')
        for page in [html*2,html.replace('123456','0123456'),'<body>Delivered</body>']:
            with self.assertRaises(PublicError):parse('Cargus','123456',200,page)

    def test_fan_negative(self):
        with self.assertRaisesRegex(PublicError,'invalid_format'):
            parse('FAN Courier','INVALID-TEST',422,'{"message":"The reference.0 format is invalid."}')

    def test_fan_status(self):
        for code,expected in [('H10','in_transit'),('S1','out_for_delivery'),('S2','delivered'),('S43','returned'),('X','unknown')]:
            text = json.dumps({'awbNumber':123456,'events':[{'id':'H0'},{'id':code}]})
            self.assertEqual(parse('FAN Courier','123456',200,text),expected)
            with self.assertRaises(PublicError):parse('FAN Courier','123455',200,text)

    def test_gls_negative(self):
        self.assertEqual(parse('GLS','INVALID-TEST',404,'{"lastError":"E000"}'),'not_found')
        with self.assertRaises(PublicError):parse('GLS','123456',404,'{}')

    def test_gls_current(self):
        bar = [{'status':'INDELIVERY','imageStatus':'CURRENT'}, {'status':'DELIVERED','imageStatus':'PENDING'}]
        parcel = {'tuNo':'123456','progressBar':{'statusBar':bar}}
        def make(n):return json.dumps({'tuStatus':[parcel]*n})
        self.assertEqual(parse('GLS','123456',200,make(1)),'out_for_delivery')
        with self.assertRaises(PublicError):parse('GLS','123456',200,make(2))
        bar[1]['imageStatus']='CURRENT'
        with self.assertRaises(PublicError):parse('GLS','123456',200,make(1))

    def test_fail_closed(self):
        for name in ['GLS','FAN Courier','Cargus']:
            for code in [200,302,403,429,500]:
                with self.assertRaises(PublicError):parse(name,'123456',code,'Just a moment...')
