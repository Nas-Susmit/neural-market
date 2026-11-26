import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import Chart from "chart.js/auto";
import type { Plugin } from "chart.js";
import "./style.css";
import { planningTools } from "./learning";
import { LearnPage } from "./LearnPage";
import { Notes } from "./Notes";

type Quote = {symbol: string; sector: string; close: number | null; change?: number; session?: string; fetched_at?: string; provisional?: boolean};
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

function useData<T>(path: string | null, refreshMs = 0) {
  const [state, setState] = useState<{path:string|null;data?:T;error?:string}>({path:null});
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const load = () => api<T>(path,controller.signal).then(data => setState({path,data})).catch(error => {
      if (!controller.signal.aborted) {
        setState(previous => previous.path === path && previous.data ? previous : {path,error:error.message});
      }
    });
    void load();
    const timer = refreshMs ? window.setInterval(load, refreshMs) : undefined;
    return () => {
      controller.abort();
      if (timer !== undefined) window.clearInterval(timer);
    };
  }, [path, refreshMs]);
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

function MarketPulse({quotes,onOpen}:{quotes:Quote[];onOpen:(s:string)=>void}) {
  const session=quotes.filter(row=>row.change!=null).map(row=>row.session??"").sort().at(-1);
  const daily=quotes.filter((row):row is Quote & {change:number} => row.session===session && row.change!=null);
  const up=daily.filter(row=>row.change>0).sort((a,b)=>b.change-a.change);
  const down=daily.filter(row=>row.change<0).sort((a,b)=>a.change-b.change);
  const movers=[...daily].sort((a,b)=>Math.abs(b.change)-Math.abs(a.change));
  const bySector = new Map<string, number[]>();
  for (const row of daily) {
    const values=bySector.get(row.sector)??[];
    values.push(row.change);
    bySector.set(row.sector,values);
  }
  const sectors=[...bySector.entries()].map(([name,changes])=>({
    name,coverage:changes.length,total:quotes.filter(row=>row.sector===name).length,
    gainers:changes.filter(value=>value>0).length,losers:changes.filter(value=>value<0).length,
    average:changes.reduce((a,b)=>a+b,0)/changes.length,
  })).filter(row=>row.coverage>=Math.ceil(row.total/2)).sort((a,b)=>b.average-a.average);
  const leading=sectors[0];
  const lagging=sectors.at(-1);
  const provisional=daily.some(row=>row.provisional);
  const moversGroups=[["Biggest moves",movers],["Top gainers",up],["Top losers",down]] as const;
  if (!daily.length) return <Message pending="Session rankings will appear when valid prices arrive."/>;
  return <>
    <p className="muted session-note">Session {session} · {provisional?"Latest available intraday marks":"Latest reported session levels"} · {daily.length} of {quotes.length} stocks included. Yahoo Finance marks may be delayed.</p>
    <div className="metrics">
      <Metric name="Market breadth" value={up.length>down.length?"Bullish":down.length>up.length?"Bearish":"Balanced"} detail={up.length+" advancing / "+down.length+" declining / "+(daily.length-up.length-down.length)+" flat"}/>
      <Metric name="Leading sector" value={leading?.name??"—"} detail={leading?pct(leading.average)+" equal-weight move":undefined}/>
      <Metric name="Lagging sector" value={lagging?.name??"—"} detail={lagging?pct(lagging.average)+" equal-weight move":undefined}/>
    </div>
    <div className="market-ranks">{moversGroups.map(([name,rows])=><section className="panel section" key={name}><h2>{name}</h2>
      {rows.length?<ol className="rank-list">{rows.slice(0,5).map(row=><li key={row.symbol}>
        <button className="link" onClick={()=>onOpen(row.symbol)}>{row.symbol}</button>
        <span className={row.change>=0?"positive":"negative"}>{pct(row.change)}</span>
      </li>)}</ol>:<p className="muted">No stocks in this group.</p>}</section>)}</div>
    {sectors.length>0&&<section className="panel section"><h2>Sector trends</h2>
      <p className="muted">Equal-weight moves for tracked stocks. Each sector shown has data for at least half of its tracked companies.</p>
      <div className="table-scroll"><table><thead><tr><th>Sector</th><th>Average move</th><th>Advancers</th><th>Decliners</th><th>Coverage</th></tr></thead>
      <tbody>{sectors.map(row=><tr key={row.name}><td>{row.name}</td><td className={row.average>=0?"positive":"negative"}>{pct(row.average)}</td><td>{row.gainers}</td><td>{row.losers}</td><td>{row.coverage} / {row.total}</td></tr>)}</tbody></table></div>
    </section>}
  </>;
}

function Market({quotes,favorites,onOpen,onFavorite}:{quotes:Quote[];favorites:string[];onOpen:(s:string)=>void;onFavorite:(s:string)=>void}) {
  const [query,setQuery]=useState("");
  const [sector,setSector]=useState("All sectors");
  const [only,setOnly]=useState(false);
  const [compare,setCompare]=useState<string[]>([]);
  const sectors=[...new Set(quotes.map(q=>q.sector))];
  const visible=quotes.filter(q=>(!only||favorites.includes(q.symbol))&&(sector==="All sectors"||q.sector===sector)&&q.symbol.toLowerCase().includes(query.toLowerCase()));
  const first=useData<Research>(compare[0]?"/stocks/"+encodeURIComponent(compare[0])+"?sessions=120":null);
  const second=useData<Research>(compare[1]?"/stocks/"+encodeURIComponent(compare[1])+"?sessions=120":null);
  const firstPrices=first.data?.prices??[], secondByDate=new Map(second.data?.prices.map(row=>[row.date,row.Close]));
  const common=firstPrices.filter(row=>secondByDate.has(row.date));
  const change=(value:number,base:number)=>(value/base-1)*100;

  return <>
    <Heading title="Market overview" desc="Explore NSE price history, compare companies, and keep a watchlist."/>
    <div className="metrics"><Metric name="Tracked stocks" value={String(quotes.length)}/><Metric name="Sectors" value={String(sectors.length)}/><Metric name="Watchlist" value={String(favorites.length)}/><Metric name="Latest session" value={quotes.map(q=>q.session??"").sort().at(-1)||"—"}/></div>
    <MarketPulse quotes={quotes} onOpen={onOpen}/>
    <section className="panel section">
      <div className="section-head"><h2>Stock universe</h2><div className="controls">
        <input aria-label="Search symbol" placeholder="Search symbol" value={query} onChange={e=>setQuery(e.target.value)}/>
        <select aria-label="Filter by sector" value={sector} onChange={e=>setSector(e.target.value)}>{["All sectors",...sectors].map(s=><option key={s}>{s}</option>)}</select>
        <button className={only?"active":""} onClick={()=>setOnly(!only)} aria-pressed={only}>Watchlist</button>
      </div></div>
      <div className="table-scroll"><table><thead><tr><th>Symbol</th><th>Sector</th><th>Close</th><th>Session move</th><th>Session</th><th>Watchlist</th><th>Compare</th></tr></thead>
      <tbody>{visible.map(q=><tr key={q.symbol}><td><button className="link" onClick={()=>onOpen(q.symbol)}>{q.symbol}</button></td><td>{q.sector}</td><td>{money(q.close)}</td><td className={q.change==null?"":q.change>=0?"positive":"negative"}>{pct(q.change)}</td><td>{day(q.session)}</td>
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


type PlanMetric = {label:string;value:number;unit:"money"|"percent"|"months"};
function Calculators() {
  const [kind,setKind]=useState("budget");
  const [result,setResult]=useState<PlanMetric[]>();
  const [error,setError]=useState<string>();
  const [pending,setPending]=useState(false);
  const tool=planningTools[kind];
  const groups=[...new Set(Object.values(planningTools).map(item=>item.group))];

  async function submit(e:React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(undefined); setResult(undefined); setPending(true);
    const values=Object.fromEntries([...new FormData(e.currentTarget)].map(([key,value])=>[key,Number(value)]));
    try {
      setResult(await api<PlanMetric[]>("/planning/"+kind,undefined,values));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setPending(false);
    }
  }

  return <>
    <Heading title="Finance calculators" desc="Plan cash flow, debt, savings, retirement and tax scenarios using your own figures."/>
    <section className="panel section calculator-tools">
      <label>Calculator<select aria-label="Calculator" value={kind} disabled={pending}
        onChange={event=>{setKind(event.target.value);setResult(undefined);setError(undefined);}}>
        {groups.map(group=><optgroup key={group} label={group}>
          {Object.entries(planningTools).filter(([,item])=>item.group===group)
            .map(([key,item])=><option key={key} value={key}>{item.title}</option>)}
        </optgroup>)}
      </select></label>
    </section>
    <form key={kind} className="panel section" onSubmit={submit}>
      <h2>{tool.title}</h2><p className="muted">{tool.description}</p>
      <div className="form-grid">{tool.fields.map(([key,label,value,min,max,step])=>
        <label key={key}>{label}<input name={key} type="number" min={min} max={max}
          step={step??"any"} defaultValue={value} required/></label>)}</div>
      <button className="primary" disabled={pending}>{pending?"Calculating…":"Calculate"}</button>
    </form>
    {error&&<Message error={error}/>}
    {result&&<div className="metrics" role="status">{result.map(row=>
      <Metric key={row.label} name={row.label} value={
        row.unit==="percent"?pct(row.value):row.unit==="months"?fmt(row.value)+" months":money(row.value)
      }/>)}</div>}
    <Notes scope={"calculator:"+kind} title={tool.title}/>
  </>;
}

const indiaDate = new Intl.DateTimeFormat("en-IN", {
  timeZone:"Asia/Kolkata", weekday:"short", day:"numeric", month:"short", year:"numeric",
});
const indiaClock = new Intl.DateTimeFormat("en-IN", {
  timeZone:"Asia/Kolkata", hour:"2-digit", minute:"2-digit", second:"2-digit", hour12:false,
});
const indiaPublished = new Intl.DateTimeFormat("en-IN", {
  timeZone:"Asia/Kolkata", day:"numeric", month:"short", hour:"2-digit", minute:"2-digit",
});
const indexNames=["NIFTY 50","SENSEX","BANK NIFTY"];
type Index = {name:string; close:number|null; change?:number; session?:string; provisional?:boolean};

function MarketStrip({demo}:{demo:boolean}) {
  const data=useData<Index[]>("/indices",60000);
  const [now,setNow]=useState(()=>new Date());
  useEffect(()=>{
    const timer=window.setInterval(()=>setNow(new Date()),1000);
    return ()=>window.clearInterval(timer);
  },[]);
  return <div className="market-strip" aria-label="Indian market indicators">
    <time className="market-clock" dateTime={now.toISOString()}>
      <span>{indiaDate.format(now)}</span><strong>{indiaClock.format(now)} IST</strong>
    </time>
    <div className="index-list">{indexNames.map(name=>{
      const row=data.data?.find(item=>item.name===name);
      return <div className="index-quote" key={name}>
        <span>{name}</span>
        <strong>{row?.close!=null?fmt(row.close):"—"}</strong>
        <small className={row?.change==null?"":row.change>=0?"positive":"negative"}>{pct(row?.change)}</small>
        <small className="quote-date">{row?.session?day(row.session):demo?"Demo mode":data.error?"Unavailable":"—"}</small>
      </div>;
    })}</div>
  </div>;
}

function News() {
  const [period,setPeriod]=useState<"today"|"week">("today");
  const {data,error}=useData<Article[]>("/market/news?period="+period,600000);
  return <>
    <Heading title="Market headlines" desc="Top stories from the Indian financial markets, with links to the original coverage."/>
    <div className="tabs" role="group" aria-label="Headline period">
      <button className={period==="today"?"active":""} aria-pressed={period==="today"} onClick={()=>setPeriod("today")}>Today</button>
      <button className={period==="week"?"active":""} aria-pressed={period==="week"} onClick={()=>setPeriod("week")}>Past 7 days</button>
    </div>
    {!data?.length&&<Message error={error} pending={data?"No headlines are available for this period.":"Loading market headlines…"}/>}
    {data?.length ? <section className="panel section headline-list"><h2>{period==="today"?"Today's highlights":"Weekly highlights"}</h2>
      {data.map((article,index)=><article className={index===0?"story lead-story":"story"} key={article.url}>
        <a href={article.url} target="_blank" rel="noreferrer">{article.title}</a>
        <small>{article.publisher} · {indiaPublished.format(new Date(article.published_at))} IST</small>
      </article>)}
      <p className="muted">Headlines from Google News. Publication times are shown in IST.</p>
    </section>:null}
  </>;
}

const pages=[
  ["home","Home"],["markets","Market overview"],["stocks","Stock research"],["models","Model performance"],
  ["strategy","Strategy lab"],["funds","Mutual funds"],["news","News"],["learn","Learn"],["calculators","Calculators"],
] as const;
type Page=typeof pages[number][0];
const currentPage=():Page=>pages.find(([id])=>"#"+id===window.location.hash)?.[0]??"home";
const homeTiles: {page:Page;title:string;description:string}[] = [
  {page:"markets",title:"Explore the market",description:"Follow 45 NSE companies, daily movers and sector breadth."},
  {page:"stocks",title:"Research a stock",description:"Review charts, company news, forecasts and model explanations."},
  {page:"strategy",title:"Test a strategy",description:"Change the rules and costs, then inspect the backtest."},
  {page:"news",title:"Read market headlines",description:"Catch up on the day's highlights or scan the past week."},
  {page:"funds",title:"Compare mutual funds",description:"Look up NAV history and AMFI category flows."},
  {page:"calculators",title:"Plan your finances",description:"Work through savings, credit, retirement and tax scenarios."},
];

function Logo() {
  return <span className="market-logo" aria-hidden="true"><i/><i/><i/></span>;
}

function Navigation({page,navigate}:{page:Page;navigate:(page:Page)=>void}) {
  const [hovered,setHovered]=useState(false);
  const [pinned,setPinned]=useState(false);
  const trigger=useRef<HTMLButtonElement>(null);
  const region=useRef<HTMLDivElement>(null);
  const open=hovered||pinned;
  const title=pages.find(([id])=>id===page)?.[1]??"Home";
  const quote="Research the market. Compare the evidence. Know your assumptions.";

  useEffect(()=>{setHovered(false);setPinned(false);},[page]);
  useEffect(()=>{
    if(!pinned)return;
    const dismiss=(event:PointerEvent)=>{
      if(event.target instanceof Node&&!region.current?.contains(event.target)){
        setPinned(false);
        setHovered(false);
      }
    };
    document.addEventListener("pointerdown",dismiss);
    return ()=>document.removeEventListener("pointerdown",dismiss);
  },[pinned]);

  function close() {
    setHovered(false);
    setPinned(false);
  }

  return <div ref={region} className="navigation glass" data-open={open}
    onPointerEnter={event=>{if(event.pointerType==="mouse")setHovered(true);}}
    onPointerLeave={event=>{if(event.pointerType==="mouse")setHovered(false);}}
    onBlur={event=>{if(!event.currentTarget.contains(event.relatedTarget))setPinned(false);}}
    onKeyDown={event=>{if(event.key==="Escape"&&open){event.preventDefault();close();trigger.current?.focus();}}}>
    <div className="navigation-row">
      <button ref={trigger} className="navigation-trigger" type="button" aria-expanded={open}
        aria-controls="navigation-options" aria-label={title+" — page navigation"}
        onClick={()=>{if(pinned){close();}else{setPinned(true);}}}>
        <Logo/><span>{title}</span><span className="nav-chevron" aria-hidden="true">⌄</span>
      </button>
      <div className="nav-quote" aria-hidden={open}>
        <div className="nav-quote-track"><span>{quote}</span><span aria-hidden="true">{quote}</span></div>
      </div>
    </div>
    <div className="navigation-tray glass" inert={!open} aria-hidden={!open}>
      <nav id="navigation-options" aria-label="Main navigation">
        {pages.map(([id,name])=><a key={id} href={"#"+id} className={page===id?"current":""}
          aria-current={page===id?"page":undefined} onClick={event=>{
            if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
            event.preventDefault();
            close();
            navigate(id);
            window.requestAnimationFrame(()=>document.getElementById("page-content")?.focus({preventScroll:true}));
          }}>{name}</a>)}
      </nav>
    </div>
  </div>;
}

const featuredCompanies=["TCS","RELIANCE","HDFCBANK"];

function Home({navigate,onResearch}:{navigate:(page:Page)=>void;onResearch:(symbol:string)=>void}) {
  const [symbol,setSymbol]=useState(featuredCompanies[0]);
  const {data,error}=useData<Research>("/stocks/"+symbol+"?sessions=60");
  const prices=data?.prices??[];
  const first=prices[0];
  const last=prices.at(-1);
  const previous=prices.at(-2);
  const sessionChange=last&&previous?last.Close/previous.Close-1:null;
  return <>
    <section className="research-hero glass" aria-label="Neural Markets research desk">
      <div className="research-intro">
        <div className="research-brand"><Logo/><span>Neural Markets</span></div>
        <h1>The Indian market,<br/> in focus.</h1>
        <p>Follow the session across 45 NSE companies. Take an idea from price action and headlines to model evidence and a cost-aware backtest.</p>
        <div className="controls">
          <button className="primary" onClick={()=>navigate("markets")}>Open market overview</button>
          <button onClick={()=>navigate("strategy")}>Explore Strategy Lab</button>
        </div>
        <dl className="research-coverage">
          <div><dt>Companies</dt><dd>45</dd></div>
          <div><dt>Sectors</dt><dd>12</dd></div>
          <div><dt>Trained models</dt><dd>20</dd></div>
        </dl>
      </div>
      <section className="research-preview" aria-labelledby="featured-research">
        <div className="section-head">
          <h2 id="featured-research">On the research desk</h2>
          <div className="preview-switch" role="group" aria-label="Featured companies">
            {featuredCompanies.map(company=><button type="button" key={company} aria-pressed={symbol===company}
              className={symbol===company?"active":""} onClick={()=>setSymbol(company)}>{company}</button>)}
          </div>
        </div>
        <div className="preview-quote">
          <div><span className="muted">{symbol}{data?" · "+data.sector:""}</span><strong>{money(last?.Close)}</strong></div>
          <span className={sessionChange==null?"muted":sessionChange>=0?"positive":"negative"}>
            {sessionChange==null?"—":pct(sessionChange)+" last session"}
          </span>
        </div>
        {last ? <Plot labels={prices.map(row=>day(row.date))} label={symbol+" research preview price history"}
          series={[{label:"Adjusted close",values:prices.map(row=>row.Close),color:chartColors.primary}]}/>
          : <Message error={error} pending="Loading the latest saved price history…"/>}
        <div className="preview-footer">
          <small>{first&&last?`Adjusted close · ${day(first.date)} to ${day(last.date)}`:"Daily price snapshot"}</small>
          <button className="link" onClick={()=>onResearch(symbol)}>Research {symbol} <span aria-hidden="true">↗</span></button>
        </div>
      </section>
    </section>
    <section className="home-workspace" aria-labelledby="workspace-heading">
      <h2 id="workspace-heading">Your research workspace</h2>
      <div className="home-links">
        {homeTiles.map(tile=><button key={tile.page} className="home-tile glass" onClick={()=>navigate(tile.page)}>
          <strong>{tile.title}<span aria-hidden="true"> ↗</span></strong><span>{tile.description}</span>
        </button>)}
      </div>
    </section>
  </>;
}

function App() {
  const [page,setPage]=useState<Page>(currentPage);
  const [symbol,setSymbol]=useState("TCS");
  const [favorites,setFavorites]=useState<string[]>(()=>{
    try {
      const items=JSON.parse(localStorage.getItem("neural-markets-watchlist")??"[]");
      return Array.isArray(items)?items.filter(item=>typeof item==="string"):[];
    } catch {return [];}
  });
  const needsQuotes=["markets","stocks","models","strategy"].includes(page);
  const quotes=useData<Quote[]>(needsQuotes?"/market":null,180000);
  const config=useData<{data_mode:string}>("/config");
  const demo=config.data?.data_mode==="demo";
  const symbols=quotes.data?.map(q=>q.symbol)??["TCS"];
  useEffect(()=>{
    const change=()=>{setPage(currentPage());window.scrollTo({top:0});};
    window.addEventListener("hashchange",change);
    return ()=>window.removeEventListener("hashchange",change);
  },[]);

  function toggleFavorite(s:string) {
    const next=favorites.includes(s)?favorites.filter(item=>item!==s):[...favorites,s];
    setFavorites(next);
    try {localStorage.setItem("neural-markets-watchlist",JSON.stringify(next));} catch { /* storage unavailable */ }
  }

  function navigate(next:Page) {
    if (next!==page) window.location.hash=next;
    setPage(next);
    window.scrollTo({top:0});
  }

  return <div className="shell">
    <header className="site-header">
      <MarketStrip demo={demo}/>
      <Navigation page={page} navigate={navigate}/>
    </header>
    <main key={page} id="page-content" tabIndex={-1} className="page-content">
      {demo&&<p className="notice">Synthetic demonstration data</p>}
      {(page==="stocks"||page==="models")&&<div className="toolbar">
        <label>Company<select aria-label="Research stock" value={symbol} onChange={e=>setSymbol(e.target.value)}>
          {symbols.map(s=><option key={s}>{s}</option>)}
        </select></label>
      </div>}
      {page==="home"&&<Home navigate={navigate} onResearch={ticker=>{setSymbol(ticker);navigate("stocks");}}/>}
      {page==="markets"&&(quotes.data?<Market quotes={quotes.data} favorites={favorites} onFavorite={toggleFavorite}
        onOpen={s=>{setSymbol(s);navigate("stocks");}}/>:<><Heading title="Market overview"/><Message error={quotes.error}/></>)}
      {page==="stocks"&&<ResearchPage key={symbol} symbol={symbol}/>}
      {page==="models"&&<Operations symbol={symbol}/>}
      {page==="strategy"&&<StrategyLab key={quotes.data?"market":"pending"} symbols={symbols}
        initial={symbol} session={quotes.data?.find(row=>row.symbol===symbol)?.session}/>}
      {page==="funds"&&<Funds/>}
      {page==="news"&&<News/>}
      {page==="learn"&&<LearnPage/>}
      {page==="calculators"&&<Calculators/>}
    </main>
    <footer className="site-footer"><a href="/docs" target="_blank" rel="noreferrer">API documentation ↗</a></footer>
  </div>;
}

createRoot(document.getElementById("root")!).render(<App/>);
