import json, re, urllib.request, datetime, pathlib, sys, os
from html.parser import HTMLParser
from zoneinfo import ZoneInfo

ROOT=pathlib.Path(__file__).resolve().parent
items=[
('白米','1451005000101'),('大陸妹','2200005800101'),('豬里肌','2410009700101'),
('台灣鯛','2103124800101'),('鮭魚','2103115100101'),('衛生紙','1220104000101'),
('橄欖油','1461290200101'),('牛奶','1501005400101'),('麵包','2300002300101'),
('蘋果','2212000500104'),('香蕉','2217018200101'),('青蔥','2203117000101'),
('老薑','2203014500101'),('蒜頭','2203018000101')]
class JSONLD(HTMLParser):
 def __init__(self): super().__init__(); self.capture=False; self.buf=''; self.docs=[]
 def handle_starttag(self,tag,attrs):
  if tag=='script' and dict(attrs).get('type')=='application/ld+json': self.capture=True; self.buf=''
 def handle_data(self,data):
  if self.capture: self.buf+=data
 def handle_endtag(self,tag):
  if tag=='script' and self.capture:
   try:self.docs.append(json.loads(self.buf))
   except ValueError:pass
   self.capture=False
def walk(obj):
 if isinstance(obj,dict):
  yield obj
  for v in obj.values():yield from walk(v)
 elif isinstance(obj,list):
  for v in obj:yield from walk(v)
def request(url):
 req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (compatible; PriceTracker/1.0)','Accept':'text/html'})
 with urllib.request.urlopen(req,timeout=25) as r: return r.read(4_000_000).decode('utf8','replace')
path=ROOT/'prices.json'
try: data=json.loads(path.read_text())
except (OSError,ValueError): data={'items':{}}
custom=data.setdefault('custom_items', {})
new_id=os.environ.get('ITEM_ID','').strip()
new_name=os.environ.get('ITEM_NAME','').strip()
if new_id or new_name:
 if not re.fullmatch(r'[0-9]{13}',new_id) or not 1 <= len(new_name) <= 40:
  raise ValueError('新增商品需提供 13 位數商品編號及 1 至 40 字的名稱')
 if new_id in dict((pid,label) for label,pid in items):
  raise ValueError('商品已在固定清單中')
 if new_id not in custom and len(custom)>=30:
  raise ValueError('自訂商品已達 30 項上限')
 custom[new_id]=new_name
items += [(name,pid) for pid,name in custom.items()]
now=datetime.datetime.now(ZoneInfo('Asia/Taipei')).isoformat(timespec='seconds')
data['last_attempt']=now
good=0
for label,pid in items:
 url='https://online.uni-prosperity.com.tw/zh/'+pid+'.html'
 rec=data['items'].get(pid,{})
 try:
  doc=request(url)
  parser=JSONLD();parser.feed(doc)
  matches=[x for d in parser.docs for x in walk(d) if x.get('@type')=='Product' and str(x.get('sku',''))==pid]
  if not matches:
   matches=[x for d in parser.docs for x in walk(d) if x.get('@type')=='Product' and pid in str(x.get('url',''))]
  if len(matches)!=1: raise ValueError('商品識別不明')
  product=matches[0]; offers=product.get('offers',{})
  if isinstance(offers,list):
   if len(offers)!=1:raise ValueError('價格不唯一')
   offers=offers[0]
  if 'OutOfStock' in offers.get('availability',''): raise ValueError('商品缺貨')
  price=float(offers['price'])
  if offers.get('priceCurrency')!='TWD' or not 0<price<100000:raise ValueError('價格或幣別不符')
  # Keep the last successful observation separately, including within the same month.
  if rec.get('price') is not None and rec.get('checked_at'):
   rec['previous_observation']={'price':rec['price'],'checked_at':rec['checked_at'],'product_name':rec.get('product_name','')}
   old_month=rec['checked_at'][:7]
   rec.setdefault('monthly_history',{}).setdefault(old_month,rec['previous_observation'].copy())
  rec.setdefault('monthly_history',{})[now[:7]]={'price':price,'checked_at':now,'product_name':product.get('name','')}
  rec.update(label=label,price=price,checked_at=now,source=url,status='ok',product_name=product.get('name',''))
  rec.pop('error',None);good+=1
 except Exception as exc:
  rec.update(label=label,source=url,status='error',error=str(exc)[:120])
 data['items'][pid]=rec
 print(label,rec['status'],rec.get('price','無'))
data['successful_count']=good
data['total_count']=len(items)
path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
if good==0: print('全部資料來源查詢失敗',file=sys.stderr)
