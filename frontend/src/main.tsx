import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import Chart from "chart.js/auto";
import type { Plugin } from "chart.js";
import "./style.css";

type Quote = {symbol: string; sector: string; close: number | null; change?: number; session?: string; fetched_at?: string};
type Bar = {date: string; Close: number; Volume: number; RSI: number | null; SMA_20: number | null};
type Forecast = {origin_session: string; issued_at: string; target_session: string | null; model_version: string; serving_policy?: string; forecast: number; baseline: number; actual: number | null};
type Equity = {date: string; Strategy: number; "Buy and hold": number; drawdown?: number; entered: boolean; signal_pct?: number; open?: number; close?: number};
type Research = {symbol: string; sector: string; fetched_at: string | null; prices: Bar[]; model: {run:string; trained_at:string; metrics:Record<string,Record<string,number>>} | null; backtest: Equity[]};
type Strategy = {assumptions: Record<string,unknown>; metrics: Record<string,number>; sessions: Equity[]};
type Article = {title:string; url:string; publisher:string; published_at:string};
type Shap = {session:string; unit:string; contributions:{feature:string; lag:number; value:number}[]};
type Status = {as_of:string|null; exchange_date:string; symbols:Record<string,{state:string; message:string}>};
type Catalog = {code:number;name:string};
type Fund = {scheme:{scheme_name:string;scheme_category:string};nav:{date:string;NAV:number}[]};
type Flows = {period:string;source:string;categories:Record<string,string|number>[]};

const money = (v: number | null | undefined) => v == null ? "—" : new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR",maximumFractionDigits:2}).format(v);
const pct = (v: number | null | undefined) => v == null ? "—" : new Intl.NumberFormat("en-IN",{style:"percent",maximumFractionDigits:2,signDisplay:"exceptZero"}).format(v);
const day = (v: string | null | undefined) => v ? v.slice(0,10) : "—";
const fmt = (v:number) => new Intl.NumberFormat("en-IN",{maximumFractionDigits:2}).format(v);

async function api<T>(path: string, signal?: AbortSignal, body?: unknown): Promise<T> {
  const response = await fetch("/v1" + path, {signal, ...(body === undefined ? {} : {
    method:"POST", headers:{"content-type":"application/json"}, body:JSON.stringify(body),
  })});
  if (!response.ok) {
    const problem = await response.json().catch(() => null);
    throw new Error(typeof problem?.detail === "string" ? problem.detail : "The request could not be completed.");
  }
  return response.json() as Promise<T>;
}

function useData<T>(path: string | null) {
  const [state, setState] = useState<{path:string|null;data?:T;error?:string}>({path:null});
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api<T>(path,controller.signal).then(data => setState({path,data})).catch(error => {
      if (!controller.signal.aborted) setState({path,error:error.message});
    });
    return () => controller.abort();
  }, [path]);
  return state.path === path ? state : {path};
}

function Message({error, pending = "Loading…"}:{error?:string;pending?:string}) {
  return <p className={error ? "notice error" : "notice"} role={error ? "alert" : "status"}>{error ?? pending}</p>;
}

const chartColors = {
  primary: "#18573f",
  comparison: "#2f4d85",
  oscillator: "#724968",
  loss: "#9d302d",
  ink: "#2d271e",
  ticks: "#60574a",
  grid: "#e8e0d2",
} as const;

const paperChart: Plugin = {
  id: "paper-background",
  beforeDraw({ctx, width, height}) {
    ctx.save();
    ctx.globalCompositeOperation = "destination-over";
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, height);
    ctx.restore();
  },
};


function Plot({labels,series,label,type="line"}:{labels:string[];series:{label:string;values:(number|null)[];color:string}[];label:string;type?:"line"|"bar"}) {
  const canvas=useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (!canvas.current || !labels.length) return;
    const chart = new Chart(canvas.current,{
      type, plugins:[paperChart], data:{labels,datasets:series.map(item=>({
        label:item.label,data:item.values,borderColor:item.color,backgroundColor:item.color,
        pointRadius:0,tension:0.16,borderWidth:2,
      }))},
      options:{responsive:true,maintainAspectRatio:false,animation:false,interaction:{mode:"index",intersect:false},
        scales:{x:{ticks:{color:chartColors.ticks,maxTicksLimit:8},grid:{display:false}},
                y:{ticks:{color:chartColors.ticks},grid:{color:chartColors.grid}}},
        plugins:{legend:{display:series.length>1,labels:{color:chartColors.ink,usePointStyle:true}}}},
    });
    return () => chart.destroy();
  },[labels,series,type]);
  return labels.length ? <div className="chart"><canvas ref={canvas} role="img" aria-label={label}/></div> : <Message pending="No chart data yet."/>;
}

function Metric({name,value,detail}:{name:string;value:string;detail?:string}) {
  return <div className="metric panel"><span>{name}</span><strong>{value}</strong>{detail && <small>{detail}</small>}</div>;
}

function Heading({title,desc}:{title:string;desc?:string}) {
  return <header className="heading"><h1>{title}</h1>{desc && <p>{desc}</p>}</header>;
}

function EquityPlot({rows}:{rows:Equity[]}) {
  return <Plot labels={rows.map(row=>day(row.date))} label="Strategy and buy-and-hold equity chart" series={[
    {label:"XGBoost strategy",values:rows.map(row=>row.Strategy),color:chartColors.primary},
    {label:"Buy and hold",values:rows.map(row=>row["Buy and hold"]),color:chartColors.comparison},
  ]}/>;
}

function download(name:string, payload:unknown) {
  const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:"application/json"}));
  const link=document.createElement("a"); link.href=url; link.download=name; link.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

function Market({quotes,favorites,onOpen,onFavorite}:{quotes:Quote[];favorites:string[];onOpen:(s:string)=>void;onFavorite:(s:string)=>void}) {
  const [query,setQuery]=useState("");
  const [sector,setSector]=useState("All sectors");
  const [only,setOnly]=useState(false);
  const [compare,setCompare]=useState<string[]>([]);
  const sectors=[...new Set(quotes.map(q=>q.sector))];
  const portfolio=useData<{stock:string;weight:number}[]>("/portfolio");
  const visible=quotes.filter(q=>(!only||favorites.includes(q.symbol))&&(sector==="All sectors"||q.sector===sector)&&q.symbol.toLowerCase().includes(query.toLowerCase()));
  const first=useData<Research>(compare[0]?"/stocks/"+encodeURIComponent(compare[0])+"?sessions=120":null);
  const second=useData<Research>(compare[1]?"/stocks/"+encodeURIComponent(compare[1])+"?sessions=120":null);
  const firstPrices=first.data?.prices??[], secondByDate=new Map(second.data?.prices.map(row=>[row.date,row.Close]));
  const common=firstPrices.filter(row=>secondByDate.has(row.date));
  const change=(value:number,base:number)=>(value/base-1)*100;

  return <>
    <Heading title="Market overview" desc="Explore NSE price history, compare companies, and keep a watchlist."/>
    <div className="metrics"><Metric name="Tracked stocks" value={String(quotes.length)}/><Metric name="Sectors" value={String(sectors.length)}/><Metric name="Watchlist" value={String(favorites.length)}/><Metric name="Latest saved session" value={quotes.map(q=>q.session??"").sort().at(-1)||"—"}/></div>
    <section className="panel section">
      <div className="section-head"><h2>Stock universe</h2><div className="controls">
        <input aria-label="Search symbol" placeholder="Search symbol" value={query} onChange={e=>setQuery(e.target.value)}/>
        <select aria-label="Filter by sector" value={sector} onChange={e=>setSector(e.target.value)}>{["All sectors",...sectors].map(s=><option key={s}>{s}</option>)}</select>
        <button className={only?"active":""} onClick={()=>setOnly(!only)} aria-pressed={only}>Watchlist</button>
      </div></div>
      <div className="table-scroll"><table><thead><tr><th>Symbol</th><th>Sector</th><th>Close</th><th>Session move</th><th>Watchlist</th><th>Compare</th></tr></thead>
      <tbody>{visible.map(q=><tr key={q.symbol}><td><button className="link" onClick={()=>onOpen(q.symbol)}>{q.symbol}</button></td><td>{q.sector}</td><td>{money(q.close)}</td><td className={q.change==null?"":q.change>=0?"positive":"negative"}>{pct(q.change)}</td>
      <td><button aria-label={(favorites.includes(q.symbol)?"Remove ":"Save ")+q.symbol} aria-pressed={favorites.includes(q.symbol)} onClick={()=>onFavorite(q.symbol)}>{favorites.includes(q.symbol)?"Saved":"Save"}</button></td>
      <td><input type="checkbox" aria-label={"Compare "+q.symbol} checked={compare.includes(q.symbol)} disabled={compare.length===2&&!compare.includes(q.symbol)}
      onChange={()=>setCompare(compare.includes(q.symbol)?compare.filter(s=>s!==q.symbol):[...compare,q.symbol])}/></td></tr>)}</tbody></table></div>
      {!visible.length&&<Message pending="No symbols match the current filters."/>}
    </section>
    {compare.length===2&&<section className="panel section"><h2>{compare.join(" vs ")}</h2><p className="muted">Percentage change from the first shared session.</p>
    {first.error||second.error ? <Message error={first.error??second.error}/> : common.length>0 ?
      <Plot labels={common.map(row=>day(row.date))} label="Normalized stock comparison" series={[
        {label:compare[0], values:common.map(row=>change(row.Close,common[0].Close)),color:chartColors.primary},
        {label:compare[1], values:common.map(row=>change(secondByDate.get(row.date)!,secondByDate.get(common[0].date)!)),color:chartColors.comparison}]}/> :
      <Message pending={first.data&&second.data?"No shared trading sessions.":"Loading comparison…"}/>}</section>}
    {portfolio.data?.length ? <section className="panel section"><h2>Saved portfolio allocation</h2><p className="muted">Original 14-stock portfolio universe.</p><Plot type="bar" labels={portfolio.data.map(row=>row.stock)} label="Saved portfolio allocation percentages" series={[{label:"Weight (%)",values:portfolio.data.map(row=>row.weight*100),color:chartColors.comparison}]}/></section> : null}
  </>;
}

function Ledger({symbol}:{symbol:string}) {
  const {data,error}=useData<{forecasts:Forecast[]}>("/forecasts/"+encodeURIComponent(symbol));
  if (!data) return <Message error={error}/>;
  const rows=data.forecasts, scored=rows.filter(row=>row.actual!=null).reverse();
  const modelError=(r:Forecast)=>Math.abs(r.forecast-r.actual!);
  const baseError=(r:Forecast)=>Math.abs(r.baseline-r.actual!);
  const mean=(r:Forecast[],fn:(item:Forecast)=>number)=>r.reduce((a,row)=>a+fn(row),0)/r.length;
  return <>
    <div className="metrics"><Metric name="Scored" value={String(scored.length)}/><Metric name="Pending" value={String(rows.length-scored.length)}/><Metric name="Model MAE" value={scored.length?money(mean(scored,modelError)):"—"}/><Metric name="Last-close MAE" value={scored.length?money(mean(scored,baseError)):"—"}/></div>
    {scored.length>0&&<section className="panel section"><h2>Rolling absolute error</h2><Plot labels={scored.map(r=>day(r.target_session))} label="20-session rolling mean absolute error" series={[
      {label:"Model",values:scored.map((_,i)=>mean(scored.slice(Math.max(0,i-19),i+1),modelError)),color:chartColors.primary},
      {label:"Last close",values:scored.map((_,i)=>mean(scored.slice(Math.max(0,i-19),i+1),baseError)),color:chartColors.comparison}]}/></section>}
    <section className="panel section"><h2>Forecast ledger</h2>{rows.length===0 ? <Message pending="The first record appears after a successful post-close run."/> :
    <div className="table-scroll"><table><thead><tr><th>Origin</th><th>Issued (IST)</th><th>Target</th><th>Forecast</th><th>Baseline</th><th>Actual</th><th>Model</th></tr></thead>
    <tbody>{rows.map(r=><tr key={r.origin_session}><td>{r.origin_session}</td><td>{r.issued_at.replace("T"," ").slice(0,19)}</td><td>{r.target_session??"Pending"}</td><td>{money(r.forecast)}</td><td>{money(r.baseline)}</td><td>{money(r.actual)}</td><td className="mono" title={r.model_version}>{r.serving_policy==="last_close"?"Baseline · ":""}{r.model_version.slice(0,8)}</td></tr>)}</tbody></table></div>}</section>
  </>;
}

function ResearchPage({symbol}:{symbol:string}) {
  const [sessions,setSessions]=useState(250);
  const [tab,setTab]=useState("Price");
  const [showPreview,setShowPreview]=useState(false);
  const key="/stocks/"+encodeURIComponent(symbol);
  const data=useData<Research>(key+"?sessions="+sessions);
  const news=useData<Article[]>(tab==="News"?key+"/news":null);
  const shap=useData<Shap>(tab==="SHAP"?key+"/shap":null);
  const preview=useData<{origin_session:string;price:number;baseline:number;serving_policy:string}>(tab==="Forecasts"&&showPreview?key+"/preview":null);
  if (!data.data) return <><Heading title={symbol}/><Message error={data.error}/></>;
  const r=data.data,p=r.prices;
  return <>
    <Heading title={symbol} desc={r.sector+" · NSE daily adjusted prices"}/>
    <div className="metrics"><Metric name="Last saved close" value={money(p.at(-1)?.Close)} detail={day(p.at(-1)?.date)}/><Metric name="Session move" value={p.length>1?pct(p.at(-1)!.Close/p.at(-2)!.Close-1):"—"}/><Metric name="Model trained" value={day(r.model?.trained_at)} detail={r.model?.run.slice(0,12)}/><Metric name="Snapshot fetched" value={day(r.fetched_at)}/></div>
    <div className="tabs" role="group" aria-label="Research views">{["Price","Forecasts","Evaluation","Backtest","SHAP","News"].map(t=><button key={t} className={t===tab?"active":""} onClick={()=>setTab(t)}>{t}</button>)}</div>
    {tab==="Price"&&<><section className="panel section"><div className="section-head"><h2>Adjusted close</h2><select aria-label="Price history sessions" value={sessions} onChange={e=>setSessions(+e.target.value)}>{[60,120,250,500,1250].map(s=><option key={s} value={s}>{s} sessions</option>)}</select></div>
    <Plot labels={p.map(row=>day(row.date))} label="Stock price history" series={[{label:"Close",values:p.map(row=>row.Close),color:chartColors.primary},{label:"20-session average",values:p.map(row=>row.SMA_20),color:chartColors.comparison}]}/></section>
    <section className="panel section"><h2>Trading volume</h2><Plot type="bar" labels={p.map(row=>day(row.date))} label="Shares traded per session" series={[{label:"Volume",values:p.map(row=>row.Volume),color:chartColors.comparison}]}/></section>
    <section className="panel section"><h2>14-session RSI</h2><Plot labels={p.map(row=>day(row.date))} label="Relative strength index" series={[{label:"RSI",values:p.map(row=>row.RSI),color:chartColors.oscillator}]}/></section></>}
    {tab==="Forecasts"&&<><section className="panel section"><div className="section-head"><h2>Next-session preview</h2><button onClick={()=>setShowPreview(!showPreview)}>{showPreview?"Hide preview":"Calculate preview"}</button></div>{showPreview&&(preview.data?<p>{money(preview.data.price)} · {preview.data.serving_policy.replaceAll("_"," ")} · uses {preview.data.origin_session} close</p>:<Message error={preview.error}/>)}</section><Ledger symbol={symbol}/></>}
    {tab==="Evaluation"&&<section className="panel section"><h2>Held-out evaluation</h2>{r.model?<div className="table-scroll"><table><thead><tr><th>Forecast</th><th>MAE (INR)</th><th>MAPE (%)</th></tr></thead><tbody>{Object.entries(r.model.metrics).map(([name,m])=><tr key={name}><td>{name}</td><td>{fmt(m["MAE (INR)"])}</td><td>{fmt(m["MAPE (%)"])}</td></tr>)}</tbody></table></div>:<Message pending="No saved evaluation."/>}</section>}
    {tab==="Backtest"&&<section className="panel section"><h2>Saved walk-forward backtest</h2><EquityPlot rows={r.backtest}/>{r.backtest.length>0&&<button onClick={()=>download(symbol+"-backtest.json",r.backtest)}>Download backtest</button>}</section>}
    {tab==="News"&&<section className="panel section"><h2>Company headlines</h2>{news.data?.length?news.data.map((a,i)=><article className="story" key={a.url+i}><a href={a.url} target="_blank" rel="noreferrer">{a.title}</a><small>{a.publisher} · {day(a.published_at)}</small></article>):<Message error={news.error} pending={news.data?"No recent headlines available.":"Loading headlines…"}/>}</section>}
    {tab==="SHAP"&&<section className="panel section"><h2>XGBoost feature contributions</h2>{shap.data?<><p className="muted">Snapshot {shap.data.session} · {shap.data.unit}</p><div className="table-scroll"><table><thead><tr><th>Feature</th><th>Session lag</th><th>Signed impact</th></tr></thead><tbody>{shap.data.contributions.map(r=><tr key={r.feature+r.lag}><td>{r.feature.replaceAll("_"," ")}</td><td>{r.lag}</td><td className={r.value>=0?"positive":"negative"}>{r.value.toFixed(4)}</td></tr>)}</tbody></table></div></>:<Message error={shap.error} pending="Calculating feature contributions…"/>}</section>}
  </>;
}

type ModelRuns = {active: string | null; runs: {run:string;trained_at:string;serving_policy?:string;
  validation_windows?:{start:string;end:string;ensemble_mae:number;baseline_mae:number}[]}[]};
type SectorScore = {sector:string;scored:number;model_mae:number|null;baseline_mae:number|null};

function Operations({symbol}:{symbol:string}) {
  const runs=useData<ModelRuns>("/models/"+encodeURIComponent(symbol)+"/runs");
  const sectorScores=useData<SectorScore[]>("/forecast-scores");
  const status=useData<Status>("/status");
  const report=status.data;
  return <><Heading title="Model performance" desc={"Recorded forecasts and worker health · "+symbol}/><Ledger symbol={symbol}/>
    <section className="panel section"><h2>Sector forecast scores</h2>{sectorScores.data ? <div className="table-scroll"><table><thead><tr><th>Sector</th><th>Scored forecasts</th><th>Model MAE</th><th>Baseline MAE</th></tr></thead><tbody>{sectorScores.data.map(row=><tr key={row.sector}><td>{row.sector}</td><td>{row.scored}</td><td>{money(row.model_mae)}</td><td>{money(row.baseline_mae)}</td></tr>)}</tbody></table></div>:<Message error={sectorScores.error}/>}</section>
    <section className="panel section"><h2>{symbol} model versions</h2>{runs.data?.runs.length?<div className="table-scroll"><table><thead><tr><th>Model run</th><th>Trained</th><th>Serving policy</th><th>Validation wins</th><th>Status</th></tr></thead><tbody>{runs.data.runs.map(run=><tr key={run.run}><td className="mono" title={run.run}>{run.run.slice(0,12)}</td><td>{day(run.trained_at)}</td><td>{run.serving_policy==="last_close"?"Last-close baseline":"Ensemble"}</td><td>{run.validation_windows?run.validation_windows.filter(window=>window.ensemble_mae<window.baseline_mae).length+" / "+run.validation_windows.length:"—"}</td><td>{run.run===runs.data?.active?"Active":"Archived"}</td></tr>)}</tbody></table></div>:<Message error={runs.error} pending={runs.data?"No recorded experiments.":"Loading experiments…"}/>}</section>
    <section className="panel section"><h2>Forecast worker</h2>{report ? <>
      <p className="muted">Last cycle {report.as_of?.replace("T"," ").slice(0,19)??"pending"} IST{report.as_of && day(report.as_of)!==report.exchange_date?" · publication awaits the next completed session":""}</p>
      <div className="table-scroll"><table><thead><tr><th>Symbol</th><th>State</th><th>Latest job message</th></tr></thead><tbody>{Object.entries(report.symbols).map(([ticker,value])=><tr key={ticker}><td>{ticker}</td><td>{value.state}</td><td>{value.message}</td></tr>)}</tbody></table></div>
    </>:<Message error={status.error}/>}</section></>;
}

function StrategyLab({symbols,initial,session}:{symbols:string[];initial:string;session?:string}) {
  const [symbol,setSymbol]=useState(initial);
  const [threshold,setThreshold]=useState(0.5);
  const [cost,setCost]=useState(10);
  const [capital,setCapital]=useState(100000);
  const last=session ? new Date(session) : new Date();
  const first=new Date(last); first.setUTCFullYear(first.getUTCFullYear()-1);
  const [start,setStart]=useState(first.toISOString().slice(0,10));
  const [end,setEnd]=useState(last.toISOString().slice(0,10));
  const [pending,setPending]=useState(false);
  const [error,setError]=useState<string>();
  const [result,setResult]=useState<Strategy>();
  const [saved,setSaved]=useState<Strategy[]>(()=>{
    try { const runs=JSON.parse(localStorage.getItem("neural-markets-strategies")??"[]"); return Array.isArray(runs)?runs:[]; } catch { return []; }
  });
  async function submit(e:React.FormEvent) {
    e.preventDefault();setPending(true);setError(undefined);setResult(undefined);
    try {
      const run=await api<Strategy>("/strategy",undefined,{symbol,start,end,threshold_pct:threshold,cost_bps:cost,capital});
      setResult(run);
      const updated=[run,...saved].slice(0,10);
      setSaved(updated);
      try { localStorage.setItem("neural-markets-strategies",JSON.stringify(updated)); } catch { /* storage unavailable */ }
    }
    catch (err) {setError((err as Error).message);} finally {setPending(false);}
  }
  return <>
    <Heading title="Strategy lab" desc="Test an XGBoost signal against buy and hold with your own trading assumptions."/>
    <form className="panel section" onSubmit={submit}><div className="form-grid">
      <label>Stock<select value={symbol} onChange={e=>setSymbol(e.target.value)}>{symbols.map(s=><option key={s}>{s}</option>)}</select></label>
      <label>From<input type="date" required value={start} onChange={e=>setStart(e.target.value)}/></label>
      <label>To<input type="date" required value={end} onChange={e=>setEnd(e.target.value)}/></label>
      <label>Signal threshold (%)<input type="number" required min="-10" max="10" step="0.05" value={threshold} onChange={e=>setThreshold(+e.target.value)}/></label>
      <label>Cost per side (bps)<input type="number" required min="0" max="250" step="1" value={cost} onChange={e=>setCost(+e.target.value)}/></label>
      <label>Starting capital (INR)<input type="number" required min="1" max="1000000000" value={capital} onChange={e=>setCapital(+e.target.value)}/></label>
    </div><p className="muted">Signals use prior sessions. Simulated trades enter at the open and exit at the close. The benchmark excludes costs.</p><button className="primary" disabled={pending}>{pending?"Running…":"Run backtest"}</button></form>
    {saved.length>0&&<section className="panel section"><h2>Saved runs</h2><div className="controls">{saved.map((run,i)=><button key={i} type="button" disabled={pending} onClick={()=>{setError(undefined);setResult(run);}}>{String(run.assumptions.symbol)} · {String(run.assumptions.start)} · {String(run.assumptions.threshold_pct)}% / {String(run.assumptions.cost_bps_per_side)} bps</button>)}</div></section>}
    {error&&<Message error={error}/>}
    {result&&<>
      <div className="metrics">{Object.entries(result.metrics).map(([name,value])=><Metric key={name} name={name} value={name==="Trades"||name==="Sharpe ratio"?fmt(value):pct(value)}/>)}</div>
      <section className="panel section"><div className="section-head"><h2>Equity curve</h2><button onClick={()=>download(String(result.assumptions.symbol)+"-strategy.json",result)}>Download run and assumptions</button></div><EquityPlot rows={result.sessions}/></section>
      <section className="panel section"><h2>Strategy drawdown (%)</h2><Plot labels={result.sessions.map(r=>day(r.date))} label="Strategy drawdown in percent" series={[{label:"Drawdown",values:result.sessions.map(r=>(r.drawdown??0)*100),color:chartColors.loss}]}/></section>
      <section className="panel section"><h2>Trade log</h2><div className="table-scroll"><table><thead><tr><th>Session</th><th>Signal (%)</th><th>Open</th><th>Close</th><th>Equity</th></tr></thead><tbody>{result.sessions.filter(r=>r.entered).map(r=><tr key={r.date}><td>{day(r.date)}</td><td>{fmt(r.signal_pct??0)}</td><td>{money(r.open)}</td><td>{money(r.close)}</td><td>{money(r.Strategy)}</td></tr>)}</tbody></table></div>
      {!result.sessions.some(r=>r.entered)&&<Message pending="No trades met this threshold."/>}</section>
    </>}
  </>;
}

function Funds() {
  const [query,setQuery]=useState("122639"),[submitted,setSubmitted]=useState("122639"),[code,setCode]=useState(122639);
  const [years,setYears]=useState(1),[showFlows,setShowFlows]=useState(false);
  const catalog=useData<Catalog[]>("/funds?q="+encodeURIComponent(submitted));
  const data=useData<Fund>(code?"/funds/nav/"+code:null);
  const flows=useData<Flows>(showFlows?"/funds/flows":null);
  const nav=data.data?.nav??[],latest=nav.at(-1);
  const past=(months:number)=>{
    if (!latest) return null;
    const cutoff=new Date(latest.date);cutoff.setUTCMonth(cutoff.getUTCMonth()-months);
    const prior=nav.findLast(row=>new Date(row.date)<=cutoff);
    return prior?latest.NAV/prior.NAV-1:null;
  };
  const shown=latest?nav.filter(row=>new Date(row.date).getTime()>=new Date(latest.date).getTime()-years*365.25*86400000):[];
  return <>
    <Heading title="Mutual funds" desc="Look up published NAV history and industry subscriptions and redemptions."/>
    <section className="panel section"><h2>Find a scheme</h2><form className="controls" onSubmit={e=>{e.preventDefault();setSubmitted(query.trim());}}>
      <input aria-label="Scheme name or code" value={query} minLength={2} required onChange={e=>setQuery(e.target.value)}/><button className="primary">Search</button>
    </form>
    {catalog.data ? catalog.data.length>0 ? <label className="scheme">Select a scheme<select value={catalog.data.some(r=>r.code===code)?code:""} onChange={e=>setCode(+e.target.value)}><option value="" disabled>Choose a scheme</option>{catalog.data.map(r=><option key={r.code} value={r.code}>{r.name}</option>)}</select></label> : <Message pending="No matching schemes."/> : <Message error={catalog.error}/>}</section>
    {data.data&&latest?<><div className="metrics"><Metric name="Latest NAV" value={money(latest.NAV)} detail={day(latest.date)}/>{[1,6,12].map(m=><Metric key={m} name={m+"-month NAV change"} value={pct(past(m))}/>)}</div>
    <section className="panel section"><div className="section-head"><div><h2>{data.data.scheme.scheme_name}</h2><p className="muted">{data.data.scheme.scheme_category}</p></div><select aria-label="NAV history period" value={years} onChange={e=>setYears(+e.target.value)}>{[1,3,5].map(y=><option key={y} value={y}>{y} year{y>1?"s":""}</option>)}</select></div>
    <Plot labels={shown.map(r=>day(r.date))} label="Fund NAV history" series={[{label:"NAV",values:shown.map(r=>r.NAV),color:chartColors.primary}]}/><p className="muted">MFAPI.in · NAV changes may exclude cash distributions.</p></section></>:code>0&&<Message error={data.error}/>}
    <section className="panel section"><div className="section-head"><h2>Subscriptions and redemptions</h2><button onClick={()=>setShowFlows(!showFlows)}>{showFlows?"Hide report":"Load AMFI flows"}</button></div>
    {showFlows&&(flows.data?<><p>{flows.data.period} · INR crore by category</p><div className="table-scroll"><table><thead><tr>{["Category","Subscriptions","Redemptions","Net flows"].map(k=><th key={k}>{k}</th>)}</tr></thead><tbody>{flows.data.categories.map((row,i)=><tr key={i}>{["Category","Subscriptions","Redemptions","Net flows"].map(k=><td key={k}>{typeof row[k]==="number"?fmt(row[k] as number):row[k]}</td>)}</tr>)}</tbody></table></div><a href={flows.data.source}>Source report</a></>:<Message error={flows.error}/>)}</section>
  </>;
}

const lessons = [
  ["Build a budget and emergency fund","List take-home income and track a month of expenses. Separate essentials, debt payments and flexible spending. Choose how many months of essentials your emergency target should cover."],
  ["Match goals to time horizons","Set a target amount and date for each goal. A near-term goal has less time to recover from a downturn. Diversification reduces dependence on a single company or sector."],
  ["Read a mutual-fund factsheet","Compare scheme objective, plan type, fees, exit loads and risk. NAV is the value per unit. With a SIP, each scheduled instalment buys units at the applicable NAV."],
  ["Interpret model results","Compare errors to a previous-close baseline. A backtest depends on its period, rules and costs. SHAP shows how features contributed within a model."],
];

function Learn() {
  return <><Heading title="Learn personal finance" desc="Practical foundations for budgeting, investing and evaluating market research."/>
    <div className="lesson-grid">{lessons.map(([title,copy])=><section className="panel section" key={title}><h2>{title}</h2><p>{copy}</p></section>)}</div><a href="https://investor.sebi.gov.in/moneymatters.html" target="_blank" rel="noreferrer">SEBI investor education</a></>;
}

const calculators:Record<string,{label:string;fields:[string,string,number,number,number][]}> = {
  growth:{label:"SIP and lump sum",fields:[["principal","Starting amount (INR)",10000,0,1e12],["monthly","Monthly contribution (INR)",5000,0,1e12],["annual_rate","Assumed annual return (%)",8,-99,100],["years","Years",10,1,100]]},
  loan:{label:"Loan EMI",fields:[["principal","Loan amount (INR)",500000,0,1e12],["annual_rate","Annual interest rate (%)",9,0,100],["months","Months",60,1,600]]},
  cagr:{label:"CAGR",fields:[["principal","Starting amount (INR)",10000,0.01,1e12],["end_value","Ending amount (INR)",15000,0,1e12],["years","Years",3,1,100]]},
  budget:{label:"Monthly budget",fields:[["income","Monthly take-home income (INR)",50000,0,1e12],["essentials","Essential expenses (INR)",20000,0,1e12],["other","Other expenses and debt (INR)",10000,0,1e12],["months","Months to cover",3,1,24]]},
};

function Calculators() {
  const [kind,setKind]=useState("growth");
  const [result,setResult]=useState<Record<string,number>>();
  const [error,setError]=useState<string>();
  async function submit(e:React.FormEvent<HTMLFormElement>) {
    e.preventDefault();setError(undefined);setResult(undefined);
    const values=Object.fromEntries([...new FormData(e.currentTarget)].map(([key,value])=>[key,Number(value)]));
    try {setResult(kind==="budget"?{"Monthly amount left":values.income-values.essentials-values.other,
      "Emergency fund target":values.months*values.essentials}:await api<Record<string,number>>("/calculators/"+kind,undefined,values));}
    catch (err) {setError((err as Error).message);}
  }
  return <><Heading title="Finance calculators" desc="Work through scenarios using your own numbers."/><div className="tabs">
    {Object.entries(calculators).map(([k,value])=><button className={kind===k?"active":""} key={k} onClick={()=>{setKind(k);setResult(undefined);setError(undefined);}}>{value.label}</button>)}</div>
    <form key={kind} className="panel section" onSubmit={submit}><div className="form-grid">{calculators[kind].fields.map(([key,label,value,min,max])=>
    <label key={key}>{label}<input name={key} type="number" min={min} max={max} step={key==="months"||key==="years"?1:"any"} defaultValue={value} required/></label>)}</div>
    <p className="muted">{kind==="growth"?"Assumes a constant effective annual return and month-end contributions. Excludes fees, taxes and inflation.":kind==="loan"?"Assumes a fixed rate and equal monthly payments. Excludes fees.":kind==="cagr"?"Assumes no cash flows between the starting and ending balances.":"Use your essential monthly expenses to estimate the cash target."}</p>
    <button className="primary">Calculate</button></form>
    {error&&<Message error={error}/>}
    {result&&<div className="metrics">{Object.entries(result).map(([name,value])=><Metric key={name} name={name} value={kind==="cagr"?pct(value/100):money(value)}/>)}</div>}</>;
}

const pages=["Market overview","Stock research","Model performance","Strategy lab","Mutual funds","Learn","Calculators"] as const;
type Page=typeof pages[number];
function App() {
  const [page,setPage]=useState<Page>("Market overview");
  const [symbol,setSymbol]=useState("TCS");
  const [favorites,setFavorites]=useState<string[]>(()=>{
    try {const items=JSON.parse(localStorage.getItem("neural-markets-watchlist")??"[]");return Array.isArray(items)?items.filter(item=>typeof item==="string"):[];} catch {return [];}
  });
  const quotes=useData<Quote[]>("/market");
  const config=useData<{data_mode:string}>("/config");
  const symbols=quotes.data?.map(q=>q.symbol)??["TCS"];
  function toggleFavorite(s:string) {
    const next=favorites.includes(s)?favorites.filter(item=>item!==s):[...favorites,s];
    setFavorites(next); try {localStorage.setItem("neural-markets-watchlist",JSON.stringify(next));} catch { /* storage unavailable */ }
  }
  function navigate(next:Page) {setPage(next);window.scrollTo(0,0);}
  return <div className="shell">
    <aside className="sidebar"><a className="brand" href="/" aria-label="Neural Markets home"><span className="brand-mark">N</span><span>Neural Markets<small>NSE research terminal</small></span></a>
    <nav aria-label="Main navigation">{pages.map(name=><button key={name} className={page===name?"current":""} aria-current={page===name?"page":undefined} onClick={()=>navigate(name)}>{name}</button>)}</nav><a className="api-link" href="/docs" target="_blank" rel="noreferrer">API documentation ↗</a></aside>
    <main><div className="toolbar"><span className="status-pill">{config.data?.data_mode==="demo"?"Synthetic demonstration data":"NSE · Daily snapshots"}</span>{(page==="Stock research"||page==="Model performance")&&<select aria-label="Research stock" value={symbol} onChange={e=>setSymbol(e.target.value)}>{symbols.map(s=><option key={s}>{s}</option>)}</select>}</div>
    {page==="Market overview"&&(quotes.data?<Market quotes={quotes.data} favorites={favorites} onFavorite={toggleFavorite} onOpen={s=>{setSymbol(s);navigate("Stock research");}}/>:<><Heading title="Market overview"/><Message error={quotes.error}/></>)}
    {page==="Stock research"&&<ResearchPage key={symbol} symbol={symbol}/>}
    {page==="Model performance"&&<Operations symbol={symbol}/>}
    {page==="Strategy lab"&&<StrategyLab key={quotes.data?"market":"pending"} symbols={symbols} initial={symbol} session={quotes.data?.find(row=>row.symbol===symbol)?.session}/>}
    {page==="Mutual funds"&&<Funds/>}
    {page==="Learn"&&<Learn/>}
    {page==="Calculators"&&<Calculators/>}
    </main>
  </div>;
}
createRoot(document.getElementById("root")!).render(<App/>);
