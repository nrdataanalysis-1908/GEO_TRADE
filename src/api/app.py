"""Authenticated REST API for live MetaTrader 5 data.

Run with:
    GEO_TRADE_API_KEY="<strong-secret>" uvicorn src.api.app:app --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import hmac
import os
import threading
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import HTMLResponse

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
_DEFAULT_TERMINAL = r"C:\Program Files\MetaTrader 5\terminal64.exe"


def _authorize(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> None:
    expected = os.getenv("GEO_TRADE_API_KEY", "")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured. Set GEO_TRADE_API_KEY.",
        )
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")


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
  <link rel="icon" type="image/svg+xml" href="https://raw.githubusercontent.com/nrdataanalysis-1908/GEO_TRADE/feature/geotrade-live-api/docs/assets/geotrade-hero.svg">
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
    input,textarea { width:100%; border:1px solid rgba(96,230,255,.27); border-radius:7px; background:#02060B; color:#F4FBFF; outline:none; font:13px Consolas,Monaco,monospace; }
    input { height:39px; padding:0 11px; }
    textarea { flex:1; min-height:390px; resize:vertical; padding:15px; line-height:1.75; tab-size:2; caret-color:var(--cyan); }
    input:focus,textarea:focus { border-color:var(--cyan); box-shadow:0 0 0 2px rgba(96,230,255,.09); }
    .actions { display:flex; flex-wrap:wrap; gap:8px; }
    button { border:1px solid rgba(96,230,255,.28); border-radius:6px; padding:9px 13px; color:#DFF8FF; background:#102236; font-size:11px; font-weight:700; letter-spacing:.6px; cursor:pointer; }
    button:hover { border-color:var(--cyan); background:#12314A; }
    button.primary { color:#03101A; background:linear-gradient(100deg,#60E6FF,#079BFF); border:0; }
    button:disabled { opacity:.45; cursor:not-allowed; }
    .result { flex:1; min-height:440px; margin:0; padding:15px; overflow:auto; white-space:pre; color:#D9F4FF; background:#02060B; border:1px solid rgba(96,230,255,.13); border-radius:7px; font:12px/1.65 Consolas,Monaco,monospace; }
    .empty { color:#71899A; }
    .footer { padding-top:12px; color:#708A9B; font-size:10px; letter-spacing:.8px; }
    .error { color:#FF9DAD; }
    @media(max-width:850px) { .shell{padding:12px}.workspace{grid-template-columns:1fr}.pane{min-height:470px}textarea{min-height:270px}.result{min-height:300px}header{align-items:flex-start}.version{display:none} }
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
          <label for="apiKey">API KEY · X-API-KEY</label>
          <input id="apiKey" type="password" autocomplete="off" spellcheck="false" placeholder="Paste your local API key">
          <label for="query">QUERY · GRAPHQL-STYLE SYNTAX</label>
          <textarea id="query" spellcheck="false" autocapitalize="off">query {
  status
  account
  symbols(limit: 100)
  tick(symbol: "EURUSD")
}</textarea>
          <div class="actions">
            <button class="primary" id="execute">▶ EXECUTE</button>
            <button id="sample">LOAD SAMPLE</button>
            <button id="clear">CLEAR</button>
          </div>
          <div class="footer">SUPPORTED FIELDS: status · account · symbols(limit, search) · tick(symbol)</div>
        </div>
      </article>
      <article class="pane">
        <div class="pane-head"><span class="pane-title">RESPONSE</span><span class="status" id="responseMeta">JSON</span></div>
        <div class="pane-body">
          <pre class="result empty" id="result">Your query response will appear here.</pre>
          <div class="actions">
            <button id="exportJson" disabled>EXPORT JSON</button>
            <button id="exportCsv" disabled>EXPORT CSV</button>
            <button id="copy" disabled>COPY RESULT</button>
          </div>
          <div class="footer">READ-ONLY DATA · SOURCE: CONNECTED METATRADER 5 BROKER</div>
        </div>
      </article>
    </section>
  </main>
  <script>
    const sample = 'query {\n  status\n  account\n  symbols(limit: 100)\n  tick(symbol: "EURUSD")\n}';
    const $ = id => document.getElementById(id);
    let lastResult = null;
    function setStatus(message, error=false) { $('status').textContent=message; $('status').className=error?'status error':'status'; }
    function parseQuery(source) {
      const body = source.replace(/^\s*query\s*\{?/i,'').replace(/\}\s*$/,'');
      const lines = body.split(/\r?\n/).map(x=>x.trim()).filter(Boolean);
      if (!lines.length) throw new Error('Enter at least one query field.');
      const requests = [];
      for (const line of lines) {
        if (line === 'status') requests.push(['status','/api/v1/mt5/status']);
        else if (line === 'account') requests.push(['account','/api/v1/mt5/account']);
        else if (/^symbols\s*(\(.*\))?$/.test(line)) {
          const limit = (line.match(/limit\s*:\s*(\d+)/)||[])[1] || '500';
          const search = (line.match(/search\s*:\s*"([^"]+)"/)||[])[1];
          const params = new URLSearchParams({limit});
          if (search) params.set('search',search);
          requests.push(['symbols','/api/v1/mt5/symbols?'+params.toString()]);
        } else {
          const match = line.match(/^tick\s*\(\s*symbol\s*:\s*"([A-Za-z0-9._-]+)"\s*\)$/);
          if (match) requests.push(['tick_'+match[1],'/api/v1/mt5/tick/'+encodeURIComponent(match[1])]);
          else throw new Error('Unsupported query field: '+line);
        }
      }
      return requests;
    }
    async function execute() {
      const key=$('apiKey').value.trim();
      if (!key) { setStatus('API KEY REQUIRED',true); $('result').textContent='Enter your API key in the field above.'; $('result').classList.add('error'); return; }
      let requests;
      try { requests=parseQuery($('query').value); } catch(e) { setStatus('QUERY ERROR',true); $('result').textContent=e.message; $('result').classList.add('error'); return; }
      $('execute').disabled=true; setStatus('EXECUTING…'); $('result').classList.remove('empty','error'); $('result').textContent='Executing request…';
      const output={};
      try {
        for (const [name,path] of requests) {
          const response=await fetch(path,{headers:{'X-API-Key':key}});
          const data=await response.json().catch(()=>({detail:'The server returned a non-JSON response.'}));
          if (!response.ok) throw new Error(name+' · HTTP '+response.status+' · '+(data.detail||response.statusText));
          output[name]=data;
        }
        lastResult=output; $('result').textContent=JSON.stringify(output,null,2);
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
    $('execute').addEventListener('click',execute);
    $('sample').addEventListener('click',()=>{$('query').value=sample;setStatus('SAMPLE LOADED');});
    $('clear').addEventListener('click',()=>{$('query').value='';$('result').textContent='Your query response will appear here.';$('result').classList.add('empty');lastResult=null;['exportJson','exportCsv','copy'].forEach(id=>$(id).disabled=true);$('responseMeta').textContent='JSON';setStatus('READY');});
    $('exportJson').addEventListener('click',()=>{if(lastResult)download('geotrade-response.json',JSON.stringify(lastResult,null,2),'application/json');});
    $('exportCsv').addEventListener('click',()=>{
      if(!lastResult)return;
      const rows=[];
      for(const [operation,data] of Object.entries(lastResult)) {
        const records=Array.isArray(data)?data:(data.instruments||null);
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


@app.get("/health", dependencies=[Depends(_authorize)])
def health() -> dict[str, str]:
    """API process health; does not imply that the MT5 terminal is connected."""
    return {"status": "ok", "service": "geotrade-api"}


@app.get("/api/v1/mt5/status", dependencies=[Depends(_authorize)])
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


@app.get("/api/v1/mt5/account", dependencies=[Depends(_authorize)])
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
            # Sensitive credentials are never returned. This endpoint is API-key protected.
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


@app.get("/api/v1/mt5/symbols", dependencies=[Depends(_authorize)])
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


@app.get("/api/v1/mt5/tick/{symbol}", dependencies=[Depends(_authorize)])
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
