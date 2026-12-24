"""Authenticated REST API for live MetaTrader 5 data.

Run with:
    python -m uvicorn src.api.app:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import hashlib
import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse, Response

from src.mt5_session import initialize_session

app = FastAPI(
    title="GEO_TRADE | Market Intelligence API",
    version="0.1.0",
    description=(
        "NR TECH financial-market data interface. "
        "Authenticated REST access to the connected MetaTrader 5 terminal."
    ),
    docs_url=None,
    redoc_url=None,
)

_MT5_LOCK = threading.RLock()
_RATE_LIMIT_LOCK = threading.Lock()
_RATE_LIMIT_BUCKETS: dict[str, deque[float]] = {}
_RATE_LIMIT_REQUESTS = 120
_RATE_LIMIT_WINDOW_SECONDS = 60.0
_DEFAULT_TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"

_FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="globe" x1="12%" y1="8%" x2="88%" y2="92%">
      <stop offset="0" stop-color="#8BEAFF"/>
      <stop offset="0.48" stop-color="#168BFF"/>
      <stop offset="1" stop-color="#0750C8"/>
    </linearGradient>
  </defs>
  <circle cx="32" cy="32" r="28" fill="#061321" stroke="#60E6FF" stroke-width="1.5"/>
  <circle cx="32" cy="32" r="23" fill="url(#globe)"/>
  <path d="M9 32h46M32 9c-8 7-12 15-12 23s4 16 12 23m0-46c8 7 12 15 12 23s-4 16-12 23M13 21h38M13 43h38" fill="none" stroke="#DDF8FF" stroke-opacity=".8" stroke-width="1.6" stroke-linecap="round"/>
</svg>"""




def _require_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    """Fail closed unless a sufficiently strong server-side API key is configured."""
    expected = os.getenv("GEO_TRADE_API_KEY", "")
    if len(expected) < 32:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured on this server.",
        )
    if not x_api_key or not secrets.compare_digest(x_api_key, expected):
        raise HTTPException(
            status_code=401,
            detail="Missing or invalid API key.",
        )

    # Use a one-way fingerprint so the in-memory limiter never stores API keys.
    bucket_key = hashlib.sha256(expected.encode("utf-8")).hexdigest()
    now = time.monotonic()
    with _RATE_LIMIT_LOCK:
        bucket = _RATE_LIMIT_BUCKETS.setdefault(bucket_key, deque())
        cutoff = now - _RATE_LIMIT_WINDOW_SECONDS
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= _RATE_LIMIT_REQUESTS:
            retry_after = max(1, int(_RATE_LIMIT_WINDOW_SECONDS - (now - bucket[0]) + 0.999))
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Try again shortly.",
                headers={"Retry-After": str(retry_after)},
            )
        bucket.append(now)


def _open_mt5():
    try:
        import MetaTrader5 as mt5
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="MetaTrader5 Python package is unavailable on this host.",
        ) from exc

    terminal_path = os.getenv("GEO_TRADE_MT5_PATH", _DEFAULT_TERMINAL)
    if not initialize_session(mt5, terminal_path):
        raise HTTPException(
            status_code=503,
            detail=f"MetaTrader 5 is unavailable or not authenticated: {mt5.last_error()}",
        )
    return mt5


@app.get("/favicon.svg", include_in_schema=False)
def favicon() -> Response:
    """Blue globe favicon for the GEO_TRADE Query Console."""
    return Response(
        content=_FAVICON_SVG,
        media_type="image/svg+xml",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/docs", include_in_schema=False)
def branded_docs() -> HTMLResponse:
    """Branded interactive API reference using the GEO_TRADE visual identity."""
    html = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#05080D">
  <title>GEO_TRADE | Query Console</title>
  <link rel="icon" type="image/svg+xml" href="/favicon.svg?v=3">
  <style>
    :root { color-scheme: dark; --bg:#05080D; --panel:#0A111B; --panel2:#0D1926; --cyan:#60E6FF; --blue:#079BFF; --line:rgba(96,230,255,.20); --muted:#91A9B9; --white:#F2FAFF; }
    * { box-sizing:border-box; }
    html,body { margin:0; min-height:100%; background:var(--bg); color:var(--white); font-family:Inter,Segoe UI,Arial,sans-serif; }
    body { background-image:radial-gradient(ellipse at 80% 0%,rgba(0,153,255,.11),transparent 42%); }
    .shell { max-width:1600px; margin:0 auto; padding:22px 28px 28px; }
    header { display:flex; align-items:center; justify-content:space-between; gap:18px; padding:15px 19px; border:1px solid var(--line); border-radius:13px; background:linear-gradient(110deg,#07111D,#091827); box-shadow:0 10px 32px rgba(0,0,0,.25); }
    .identity { display:flex; align-items:center; gap:14px; min-width:0; }
    .mark { width:42px; height:42px; border:1px solid var(--line); border-radius:10px; display:grid; place-items:center; color:var(--cyan); font-size:19px; font-weight:800; background:#06101A; }
    h1 { margin:0; font-size:17px; letter-spacing:2px; }
    .sub { margin-top:5px; color:var(--muted); font-size:10px; letter-spacing:1.7px; }
    .version { color:var(--cyan); font-size:11px; letter-spacing:1.5px; white-space:nowrap; }
    .toolbar { display:flex; align-items:center; justify-content:space-between; gap:12px; margin:18px 0 12px; }
    .hint { color:var(--muted); font-size:12px; }
    .status { color:#9DB5C5; font-size:11px; }
    .workspace { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:14px; min-height:610px; }
    .pane { min-width:0; overflow:hidden; border:1px solid var(--line); border-radius:12px; background:var(--panel); box-shadow:0 8px 28px rgba(0,0,0,.20); display:flex; flex-direction:column; }
    .pane-head { display:flex; align-items:center; justify-content:space-between; gap:10px; padding:13px 15px; background:#0B1724; border-bottom:1px solid var(--line); }
    .pane-title { color:var(--cyan); font-size:11px; font-weight:700; letter-spacing:1.8px; }
    .pane-body { padding:14px; display:flex; flex:1; flex-direction:column; gap:10px; min-height:0; }
    label { color:#B9CEDA; font-size:11px; letter-spacing:.7px; }
    .query-controls { display:grid; grid-template-columns:minmax(100px,1fr) minmax(80px,.65fr) minmax(70px,.55fr) auto; align-items:end; gap:8px; }
    .query-controls label { display:flex; flex-direction:column; gap:5px; color:#91A9B9; font-size:9px; letter-spacing:1px; }
    .query-controls input,.query-controls select { min-width:0; width:100%; height:34px; padding:0 8px; border:1px solid rgba(96,230,255,.24); border-radius:6px; background:#02060B; color:#EAF8FF; font:11px Consolas,monospace; }
    .query-controls button { height:34px; padding:0 10px; white-space:nowrap; }
    .editor { position:relative; flex:1; min-height:390px; overflow:hidden; border:1px solid rgba(96,230,255,.27); border-radius:7px; background:#02060B; }
    .editor:focus-within { border-color:var(--cyan); box-shadow:0 0 0 2px rgba(96,230,255,.09); }
    #highlight,#query { position:absolute; inset:0; width:100%; height:100%; margin:0; padding:15px; overflow:auto; white-space:pre; tab-size:2; font:13px/1.75 Consolas,Monaco,monospace; }
    #highlight { pointer-events:none; color:#F4FBFF; }
    #query { resize:none; border:0; border-radius:0; background:transparent; color:transparent; -webkit-text-fill-color:transparent; caret-color:#FFFFFF; outline:none; }
    #query::selection { background:rgba(96,230,255,.25); }
    .tok-key { color:#60E6FF; font-weight:700; }.tok-fn { color:#70E6A0; }.tok-string { color:#D6A8FF; }.tok-number { color:#FFCA7A; }
    input { width:100%; height:39px; padding:0 11px; border:1px solid rgba(96,230,255,.27); border-radius:7px; background:#02060B; color:#F4FBFF; outline:none; font:13px Consolas,Monaco,monospace; }
    .actions { display:flex; flex-wrap:wrap; gap:8px; }
    .editor-actions,.response-actions { flex-shrink:0; }
    .response-actions { padding:0 0 2px; }
    .response-actions button,.editor-actions button { min-height:36px; }
    button { border:1px solid rgba(96,230,255,.28); border-radius:6px; padding:9px 13px; color:#DFF8FF; background:#102236; font-size:11px; font-weight:700; letter-spacing:.6px; cursor:pointer; }
    button:hover { border-color:var(--cyan); background:#12314A; }
    button.primary { color:#03101A; background:linear-gradient(100deg,#60E6FF,#079BFF); border:0; }
    button:disabled { opacity:.45; cursor:not-allowed; }
    .result { flex:1; min-height:230px; max-height:45vh; margin:0; padding:15px; overflow:auto; white-space:pre; color:#D9F4FF; background:#02060B; border:1px solid rgba(96,230,255,.13); border-radius:7px; font:12px/1.65 Consolas,Monaco,monospace; }
    .viz { display:none; border:1px solid rgba(96,230,255,.13); border-radius:7px; background:#02060B; overflow:hidden; }
    .viz-tabs { display:flex; gap:7px; padding:8px; border-bottom:1px solid var(--line); }
    .viz-tabs button.active { border-color:var(--cyan); color:var(--cyan); }
    #candleChart { display:block; width:100%; height:270px; }
    .table-wrap { display:none; max-height:320px; overflow:auto; }
    .candle-table { width:100%; border-collapse:collapse; font:11px Consolas,Monaco,monospace; white-space:nowrap; }
    .candle-table th,.candle-table td { padding:8px 10px; border-bottom:1px solid rgba(96,230,255,.10); text-align:right; }
    .candle-table th { position:sticky; top:0; background:#0B1724; color:var(--cyan); }
    .empty { color:#71899A; }
    .footer { padding-top:12px; color:#708A9B; font-size:10px; letter-spacing:.8px; }
    .error { color:#FF9DAD; }
    @media(max-width:850px) { .shell{padding:12px}.workspace{grid-template-columns:1fr}.pane{min-height:470px}.editor{min-height:270px}.result{min-height:300px}header{align-items:flex-start}.version{display:none} }
  </style>
</head>
<body>
  <main class="shell">
    <header>
      <div class="identity">
        <div class="mark">G</div>
        <div><h1>GEO_TRADE <span style="color:#60E6FF">/</span> QUERY CONSOLE</h1><div class="sub">NR TECH · MARKET INTELLIGENCE · LIVE MT5 DATA</div></div>
      </div>
      <div class="version">API v0.1.0&nbsp; · &nbsp;LOCAL SESSION</div>
    </header>
    <div class="toolbar">
      <div class="hint">Write a query, execute it, and inspect or export the response.</div>
      <div class="status" id="status">READY</div>
    </div>
    <section class="workspace">
      <article class="pane">
        <div class="pane-head"><span class="pane-title">QUERY EDITOR</span><span class="status">REQUEST</span></div>
        <div class="pane-body">
          <label for="apiKey">API KEY · SESSION ONLY (NOT SAVED)</label>
          <input id="apiKey" type="password" placeholder="Paste GEO_TRADE_API_KEY" autocomplete="off" spellcheck="false">
          <label for="query">QUERY · GRAPHQL-STYLE SYNTAX</label>
          <div class="query-controls"><label>SYMBOL<input id="candleSymbol" value="EURUSD" spellcheck="false"></label><label>TIMEFRAME<select id="candleTimeframe"><option>M1</option><option>M5</option><option>M15</option><option>M30</option><option selected>H1</option><option>H4</option><option>D1</option><option>W1</option><option>MN1</option></select></label><label>BARS<select id="candleLimit"><option>100</option><option selected>300</option><option>500</option><option>1000</option><option>2000</option><option>5000</option></select></label><button id="applyCandle">APPLY CANDLE QUERY</button></div>
          <div class="editor"><pre id="highlight" aria-hidden="true"></pre><textarea id="query" spellcheck="false" autocapitalize="off" autocomplete="off">query {
  status
  account
  symbols(limit: 100)
  tick(symbol: "EURUSD")
  candles(symbol: "EURUSD", timeframe: "H1", limit: 300)
}</textarea></div>
          <div class="actions editor-actions">
            <button class="primary" id="execute">▶ EXECUTE</button>
            <button id="sample">LOAD SAMPLE</button>
            <button id="clear">CLEAR</button>
          </div>
          <div class="footer">SUPPORTED FIELDS: status · account · symbols · tick · candles(symbol, timeframe, limit)</div>
        </div>
      </article>
      <article class="pane">
        <div class="pane-head"><span class="pane-title">RESPONSE</span><span class="status" id="responseMeta">JSON</span></div>
        <div class="pane-body">
          <div class="actions response-actions">
            <button id="exportJson" disabled>EXPORT JSON</button>
            <button id="exportCsv" disabled>EXPORT CSV</button>
            <button id="copy" disabled>COPY RESULT</button>
          </div>
          <pre class="result empty" id="result">Your query response will appear here.</pre>
          <section class="viz" id="viz"><div class="viz-tabs"><button id="chartTab" class="active">CANDLE CHART</button><button id="tableTab">OHLCV TABLE</button></div><canvas id="candleChart" width="1000" height="320"></canvas><div class="table-wrap" id="tableWrap"></div></section>
          <div class="footer">READ-ONLY DATA · SOURCE: CONNECTED METATRADER 5 BROKER</div>
        </div>
      </article>
    </section>
  </main>
  <script>
    const sample = 'query {\n  status\n  account\n  symbols(limit: 100)\n  tick(symbol: "EURUSD")\n  candles(symbol: "EURUSD", timeframe: "H1", limit: 300)\n}';
    const $ = id => document.getElementById(id);
    let lastResult = null;
    function setStatus(message, error=false) { $('status').textContent=message; $('status').className=error?'status error':'status'; }
    function parseQuery(source) {
      const body=source.replace(/^\s*query\s*\{/i,'').replace(/\}\s*$/,'');
      const requests=[], pattern=/([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(([^()]*)\))?/g;
      let match;
      while((match=pattern.exec(body))!==null) {
        const field=match[1], args=match[2]||'';
        const get=key=>{const m=args.match(new RegExp('(?:^|,)\\s*'+key+'\\s*:\\s*(?:"([^"]*)"|([0-9]+))','i'));return m?(m[1]??m[2]):null;};
        if(field==='status'||field==='account') requests.push([field,'/api/v1/mt5/'+field]);
        else if(field==='symbols') {const q=new URLSearchParams({limit:get('limit')||'500'});if(get('search'))q.set('search',get('search'));requests.push(['symbols','/api/v1/mt5/symbols?'+q]);}
        else if(field==='tick') {const sym=get('symbol');if(!sym)throw Error('tick requires symbol');requests.push(['tick_'+sym,'/api/v1/mt5/tick/'+encodeURIComponent(sym)]);}
        else if(field==='candles') {const sym=get('symbol');if(!sym)throw Error('candles requires symbol');const q=new URLSearchParams({timeframe:get('timeframe')||'H1',limit:get('limit')||'300'});requests.push(['candles_'+sym+'_'+q.get('timeframe'),'/api/v1/mt5/candles/'+encodeURIComponent(sym)+'?'+q]);}
        else throw Error('Unsupported query field: '+field);
      }
      if(!requests.length)throw Error('Enter at least one supported field.');
      return requests;
    }
    function escapeHtml(v){return v.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');}
    function highlightQuery(){
      let h=escapeHtml($('query').value);
      h=h.replace(/("(?:[^"\\]|\\.)*")/g,'<span class="tok-string">$1</span>');
      h=h.replace(/\b(query|status|account|symbols|tick|candles)\b/g,'<span class="tok-key">$1</span>');
      h=h.replace(/\b(limit|search|symbol|timeframe)\b(?=\s*:)/g,'<span class="tok-fn">$1</span>');
      h=h.replace(/\b\d+\b/g,'<span class="tok-number">$&</span>');
      $('highlight').innerHTML=h+'\n';$('highlight').scrollTop=$('query').scrollTop;$('highlight').scrollLeft=$('query').scrollLeft;
    }
    function drawCandles(rows){
      const c=$('candleChart'),x=c.getContext('2d'),w=c.width,h=c.height;x.clearRect(0,0,w,h);if(!rows.length)return;
      const lo=Math.min(...rows.map(r=>r.low)),hi=Math.max(...rows.map(r=>r.high)),range=hi-lo||1,top=18,bottom=25,left=65,right=12,ph=h-top-bottom,pw=w-left-right,py=v=>top+(hi-v)/range*ph;
      x.font='12px Consolas';x.fillStyle='#91A9B9';x.strokeStyle='rgba(96,230,255,.15)';
      for(let i=0;i<=4;i++){const y=top+i*ph/4;x.beginPath();x.moveTo(left,y);x.lineTo(w-right,y);x.stroke();x.fillText((hi-i*range/4).toFixed(5),4,y+4);}
      const step=pw/rows.length,bw=Math.max(2,Math.min(12,step*.65));
      rows.forEach((r,i)=>{const xx=left+i*step+step/2,up=r.close>=r.open,col=up?'#62E6A0':'#FF718B';x.strokeStyle=col;x.fillStyle=col;x.beginPath();x.moveTo(xx,py(r.high));x.lineTo(xx,py(r.low));x.stroke();const yy=Math.min(py(r.open),py(r.close));x.fillRect(xx-bw/2,yy,bw,Math.max(1,Math.abs(py(r.open)-py(r.close))));});
    }
    function renderCandles(data){
      const item=Object.entries(data).find(([k,v])=>k.startsWith('candles_')&&v&&Array.isArray(v.candles));
      if(!item){$('viz').style.display='none';return;}
      const rows=item[1].candles,cols=['time','open','high','low','close','tick_volume','spread','real_volume'];$('viz').style.display='block';
      $('tableWrap').innerHTML='<table class="candle-table"><thead><tr>'+cols.map(c=>'<th>'+c+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+cols.map(c=>'<td>'+String(r[c]??'')+'</td>').join('')+'</tr>').join('')+'</tbody></table>';
      $('candleChart').style.display='block';$('tableWrap').style.display='none';drawCandles(rows);
      $('chartTab').onclick=()=>{$('candleChart').style.display='block';$('tableWrap').style.display='none';$('chartTab').classList.add('active');$('tableTab').classList.remove('active');};
      $('tableTab').onclick=()=>{$('candleChart').style.display='none';$('tableWrap').style.display='block';$('tableTab').classList.add('active');$('chartTab').classList.remove('active');};
    }
    async function execute() {
      let requests;
      try { requests=parseQuery($('query').value); } catch(e) { setStatus('QUERY ERROR',true); $('result').textContent=e.message; $('result').classList.add('error'); return; }
      $('execute').disabled=true; setStatus('EXECUTING…'); $('result').classList.remove('empty','error'); $('result').textContent='Executing request…';
      const output={};
      try {
        for (const [name,path] of requests) {
          const response=await fetch(path,{headers:{'X-API-Key':$('apiKey').value}});
          const data=await response.json().catch(()=>({detail:'The server returned a non-JSON response.'}));
          if (!response.ok) throw new Error(name+' · HTTP '+response.status+' · '+(data.detail||response.statusText));
          output[name]=data;
        }
        lastResult=output; $('result').textContent=JSON.stringify(output,null,2); renderCandles(output);
        $('responseMeta').textContent=Object.keys(output).length+' RESULT(S) · JSON';
        ['exportJson','exportCsv','copy'].forEach(id=>$(id).disabled=false);
        setStatus('SUCCESS · '+Object.keys(output).length+' OPERATION(S)');
      } catch(e) {
        lastResult=null; $('result').textContent=e.message; $('result').classList.add('error');
        ['exportJson','exportCsv','copy'].forEach(id=>$(id).disabled=true);
        $('responseMeta').textContent='REQUEST FAILED'; setStatus('REQUEST FAILED',true);
      } finally { $('execute').disabled=false; }
    }
    function download(name,content,type) {
      const blob=new Blob([content],{type}); const url=URL.createObjectURL(blob);
      const a=document.createElement('a'); a.href=url; a.download=name; a.click(); URL.revokeObjectURL(url);
    }
    function flatten(value,prefix='',out={}) {
      if (Array.isArray(value)) value.forEach((v,i)=>flatten(v,prefix?prefix+'.'+i:String(i),out));
      else if (value && typeof value==='object') Object.entries(value).forEach(([k,v])=>flatten(v,prefix?prefix+'.'+k:k,out));
      else out[prefix]=value==null?'':value;
      return out;
    }
    function csvCell(value) { const s=String(value??''); return '"'+s.replace(/"/g,'""')+'"'; }
    function applyCandleControls(){
      const symbol=$('candleSymbol').value.trim(),timeframe=$('candleTimeframe').value,limit=$('candleLimit').value;
      if(!/^[A-Za-z0-9._-]+$/.test(symbol)){setStatus('INVALID SYMBOL',true);return;}
      const line='  candles(symbol: "'+symbol+'", timeframe: "'+timeframe+'", limit: '+limit+')';
      let q=$('query').value;
      if(/^[ \t]*candles\s*\([^)]*\)[ \t]*$/m.test(q)) q=q.replace(/^[ \t]*candles\s*\([^)]*\)[ \t]*$/m,line);
      else q=q.replace(/\}\s*$/,line+'\n}');
      $('query').value=q;highlightQuery();setStatus('CANDLE QUERY UPDATED');
    }
    $('applyCandle').addEventListener('click',applyCandleControls);
    $('query').addEventListener('input',highlightQuery);$('query').addEventListener('scroll',()=>{$('highlight').scrollTop=$('query').scrollTop;$('highlight').scrollLeft=$('query').scrollLeft;});highlightQuery();$('execute').addEventListener('click',execute);
    $('sample').addEventListener('click',()=>{$('query').value=sample;setStatus('SAMPLE LOADED');});
    $('clear').addEventListener('click',()=>{$('query').value='';highlightQuery();$('viz').style.display='none';$('result').textContent='Your query response will appear here.';$('result').classList.add('empty');lastResult=null;['exportJson','exportCsv','copy'].forEach(id=>$(id).disabled=true);$('responseMeta').textContent='JSON';setStatus('READY');});
    $('exportJson').addEventListener('click',()=>{if(lastResult)download('geotrade-response.json',JSON.stringify(lastResult,null,2),'application/json');});
    $('exportCsv').addEventListener('click',()=>{
      if(!lastResult)return;
      const rows=[];
      for(const [operation,data] of Object.entries(lastResult)) {
        const records=Array.isArray(data)?data:(data.instruments||data.candles||null);
        if(records) records.forEach((item,index)=>rows.push({operation,index,...flatten(item)}));
        else rows.push({operation,...flatten(data)});
      }
      const columns=[...new Set(rows.flatMap(r=>Object.keys(r)))];
      const csv=[columns.map(csvCell).join(','),...rows.map(row=>columns.map(c=>csvCell(row[c])).join(','))].join('\r\n');
      download('geotrade-response.csv','\uFEFF'+csv,'text/csv;charset=utf-8;');
    });
    $('copy').addEventListener('click',()=>{if(lastResult)navigator.clipboard.writeText(JSON.stringify(lastResult,null,2)).then(()=>setStatus('RESULT COPIED')).catch(()=>setStatus('COPY UNAVAILABLE',true));});
    $('query').addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key==='Enter')execute();});
  </script>
</body>
</html>"""
    return HTMLResponse(content=html)


def _serialize_time(value: Any) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError, OverflowError):
        return None


@app.get("/health")
def health() -> dict[str, str]:
    """API process health; does not imply that the MT5 terminal is connected."""
    return {"status": "ok", "service": "geotrade-api"}


@app.get("/api/v1/mt5/status", dependencies=[Depends(_require_api_key)])
def mt5_status() -> dict[str, Any]:
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            terminal = mt5.terminal_info()
            account = mt5.account_info()
            if terminal is None:
                raise HTTPException(
                    status_code=503,
                    detail=f"Unable to read terminal status: {mt5.last_error()}",
                )
            return {
                "connected": bool(getattr(terminal, "connected", False)),
                "authenticated": account is not None,
                "terminal": getattr(terminal, "name", None),
                "company": getattr(terminal, "company", None),
                "server": getattr(account, "server", None) if account else None,
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            mt5.shutdown()


@app.get("/api/v1/mt5/account", dependencies=[Depends(_require_api_key)])
def mt5_account() -> dict[str, Any]:
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            account = mt5.account_info()
            if account is None:
                raise HTTPException(
                    status_code=503,
                    detail=f"Account information is unavailable: {mt5.last_error()}",
                )
            # Sensitive credentials are never returned; this endpoint requires X-API-Key.
            return {
                "login": getattr(account, "login", None),
                "server": getattr(account, "server", None),
                "company": getattr(account, "company", None),
                "currency": getattr(account, "currency", None),
                "leverage": getattr(account, "leverage", None),
                "balance": getattr(account, "balance", None),
                "equity": getattr(account, "equity", None),
                "margin": getattr(account, "margin", None),
                "free_margin": getattr(account, "margin_free", None),
                "profit": getattr(account, "profit", None),
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            mt5.shutdown()


@app.get("/api/v1/mt5/symbols", dependencies=[Depends(_require_api_key)])
def mt5_symbols(
    search: str | None = Query(default=None, min_length=1, max_length=64),
    limit: int = Query(default=500, ge=1, le=5000),
) -> dict[str, Any]:
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            symbols = mt5.symbols_get()
            if symbols is None:
                raise HTTPException(
                    status_code=503,
                    detail=f"Unable to retrieve instrument catalog: {mt5.last_error()}",
                )
            normalized = search.casefold() if search else None
            rows = [
                {
                    "name": item.name,
                    "description": getattr(item, "description", None),
                    "visible": bool(getattr(item, "visible", False)),
                    "currency_base": getattr(item, "currency_base", None),
                    "currency_profit": getattr(item, "currency_profit", None),
                    "currency_margin": getattr(item, "currency_margin", None),
                    "path": getattr(item, "path", None),
                }
                for item in symbols
                if normalized is None or normalized in item.name.casefold()
            ]
            return {
                "count": len(rows),
                "returned": min(len(rows), limit),
                "instruments": rows[:limit],
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            mt5.shutdown()


_TIMEFRAMES = {"M1":"TIMEFRAME_M1","M5":"TIMEFRAME_M5","M15":"TIMEFRAME_M15","M30":"TIMEFRAME_M30","H1":"TIMEFRAME_H1","H4":"TIMEFRAME_H4","D1":"TIMEFRAME_D1","W1":"TIMEFRAME_W1","MN1":"TIMEFRAME_MN1"}

@app.get("/api/v1/mt5/candles/{symbol}", dependencies=[Depends(_require_api_key)])
def mt5_candles(symbol: str, timeframe: str = Query(default="H1", pattern="^(M1|M5|M15|M30|H1|H4|D1|W1|MN1)$"), limit: int = Query(default=300, ge=1, le=5000)) -> dict[str, Any]:
    """Return broker-provided OHLCV bars for one symbol and timeframe."""
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            if not mt5.symbol_select(symbol, True):
                raise HTTPException(status_code=404, detail=f"Instrument '{symbol}' is unavailable: {mt5.last_error()}")
            rates = mt5.copy_rates_from_pos(symbol, getattr(mt5, _TIMEFRAMES[timeframe]), 0, limit)
            if rates is None:
                raise HTTPException(status_code=503, detail=f"Unable to retrieve candles for '{symbol}': {mt5.last_error()}")
            candles = [{"time":_serialize_time(r["time"]),"open":float(r["open"]),"high":float(r["high"]),"low":float(r["low"]),"close":float(r["close"]),"tick_volume":int(r["tick_volume"]),"spread":int(r["spread"]),"real_volume":int(r["real_volume"])} for r in rates]
            return {"symbol":symbol,"timeframe":timeframe,"count":len(candles),"candles":candles,"source":"connected_mt5_broker","observed_at_utc":datetime.now(timezone.utc).isoformat()}
        finally:
            mt5.shutdown()


@app.get("/api/v1/mt5/tick/{symbol}", dependencies=[Depends(_require_api_key)])
def mt5_tick(symbol: str) -> dict[str, Any]:
    with _MT5_LOCK:
        mt5 = _open_mt5()
        try:
            if not mt5.symbol_select(symbol, True):
                raise HTTPException(
                    status_code=404,
                    detail=f"Instrument '{symbol}' is unavailable: {mt5.last_error()}",
                )
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                raise HTTPException(
                    status_code=503,
                    detail=f"No current quote available for '{symbol}': {mt5.last_error()}",
                )
            return {
                "symbol": symbol,
                "time": _serialize_time(getattr(tick, "time", None)),
                "time_msc": getattr(tick, "time_msc", None),
                "bid": getattr(tick, "bid", None),
                "ask": getattr(tick, "ask", None),
                "last": getattr(tick, "last", None),
                "volume": getattr(tick, "volume", None),
                "volume_real": getattr(tick, "volume_real", None),
                "flags": getattr(tick, "flags", None),
                "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            }
        finally:
            mt5.shutdown()
