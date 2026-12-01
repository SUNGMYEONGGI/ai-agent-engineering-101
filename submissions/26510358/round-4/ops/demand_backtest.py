"""Backtest ops/demand_signal.py: predict our sales from the ledger as of 12 h / 6 h ago, compare with what we sold since.
    python ops/demand_backtest.py      (run from round-4/)"""
import sys,time,json
sys.path.insert(0,'ops');import harness_check as h, demand_signal as ds
now=time.time()
last=h.get("/api/ledger?after=-1")[-1]["seq"]; L=[]; seq=last-16000
while True:
    p=h.get(f"/api/ledger?after={max(seq,0)}")
    if not p: break
    L+=p; seq=p[-1]["seq"]
    if len(p)<50: break
print('ledger hours',round((now-L[0]['ts'])/3600,1))
for back in (12,6):
    t0=now-back*3600
    past=[e for e in L if e['ts']<=t0]
    out=ds.compute(t0,past,cache={},visit_share=0.0215)
    fut={}
    for e in L:
        d=e.get('data') or {}
        if e['kind']=='settle' and d.get('shop')==ds.SHOP_URL and t0<e['ts']<=now and d.get('sku'): fut[d['sku']]=fut.get(d['sku'],0)+1
    pred={r['sku']:r['rate_h']*back for r in out['rows']}
    skus=set(pred)|set(fut)
    err=sum(abs(pred.get(s,0)-fut.get(s,0)) for s in skus)
    naive=sum(abs(fut.get(s,0)) for s in skus)
    print(f'back {back}h: pred total {sum(pred.values()):.1f} actual {sum(fut.values())} | abs err {err:.1f} (predict-zero err {naive})')
    for s in sorted(skus,key=lambda s:-fut.get(s,0))[:8]: print('  ',s,round(pred.get(s,0),1),fut.get(s,0))
