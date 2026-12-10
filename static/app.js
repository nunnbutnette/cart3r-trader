const $ = id => document.getElementById(id);
let current = null;
const money = n => Number(n).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:4});
const fmt = n => n == null ? "—" : Number(n).toFixed(4);
function toast(msg){const t=$("toast");t.textContent=msg;t.classList.add("show");setTimeout(()=>t.classList.remove("show"),2400)}
async function api(url,opts){const r=await fetch(url,opts);const d=await r.json();if(!r.ok)throw new Error(d.detail||"Request failed");return d}
const watchlists={stocks:["AAPL","MSFT","NVDA","TSLA","SPY"],crypto:["BTC-USD","ETH-USD","SOL-USD","XRP-USD"],forex:["EUR/USD","GBP/USD","USD/JPY","AUD/USD"]};
function fillSymbols(){const list=watchlists[$("asset").value];$("symbol").innerHTML=list.map(s=>`<option>${s}</option>`).join("");$("order-symbol").innerHTML=Object.values(watchlists).flat().map(s=>`<option>${s}</option>`).join("");loadMarket()}
function setSignal(el,signal){el.textContent=signal;el.className=signal==="BUY"?"positive":signal==="SELL"?"negative":"neutral"}
async function loadMarket(){
 try{
  const asset=$("asset").value,symbol=$("symbol").value,interval=$("interval").value;
  const d=await api(`/api/market?asset_class=${asset}&symbol=${encodeURIComponent(symbol)}&interval=${interval}`);current=d;
  $("price").textContent=fmt(d.candles.at(-1).close);$("market-label").textContent="SIMULATED · "+d.updated_at.slice(11,19)+" UTC";
  setSignal($("signal"),d.signal.signal);$("signal-sub").textContent="Rule conditions · no forecast";
  setSignal($("decision"),d.signal.signal);$("rule-text").textContent=d.signal.rule;
  $("rsi").textContent=fmt(d.indicators.rsi14);$("atr").textContent=fmt(d.indicators.atr14);
  $("stop").textContent=d.signal.illustrative_stop?fmt(d.signal.illustrative_stop):"—";
  $("target").textContent=d.signal.illustrative_target?fmt(d.signal.illustrative_target):"—";
  $("reasons").innerHTML=d.signal.reasons.map(x=>`<li>${x}</li>`).join("");
  $("ema9").textContent=fmt(d.indicators.ema9);$("ema21").textContent=fmt(d.indicators.ema21);
  $("macd").textContent=fmt(d.indicators.macd);$("macds").textContent=fmt(d.indicators.macd_signal);$("mach").textContent=fmt(d.indicators.macd_hist);
  $("chart-title").textContent=`${symbol} · ${interval}`;drawChart(d.candles);
 }catch(e){toast(e.message)}
}
function drawChart(candles){
 const c=$("chart"),ctx=c.getContext("2d"),rect=c.getBoundingClientRect(),dpr=window.devicePixelRatio||1;
 c.width=rect.width*dpr;c.height=280*dpr;ctx.scale(dpr,dpr);
 const w=rect.width,h=280,pad=22,vals=candles.slice(-100),min=Math.min(...vals.map(x=>x.low)),max=Math.max(...vals.map(x=>x.high)),range=max-min||1;
 ctx.clearRect(0,0,w,h);ctx.strokeStyle="#292d38";ctx.lineWidth=1;
 for(let j=0;j<5;j++){let y=pad+j*(h-2*pad)/4;ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke()}
 const y=v=>h-pad-(v-min)/range*(h-2*pad),step=(w-12)/vals.length;
 vals.forEach((v,i)=>{let x=6+i*step+step/2;ctx.strokeStyle=v.close>=v.open?"#36d69a":"#ff4058";ctx.fillStyle=ctx.strokeStyle;ctx.beginPath();ctx.moveTo(x,y(v.high));ctx.lineTo(x,y(v.low));ctx.stroke();let top=y(Math.max(v.open,v.close)),bottom=y(Math.min(v.open,v.close));ctx.fillRect(x-Math.max(1,step*.28),top,Math.max(2,step*.56),Math.max(1,bottom-top))});
 ctx.fillStyle="#9298a7";ctx.font="10px monospace";ctx.fillText(max.toFixed(2),4,12);ctx.fillText(min.toFixed(2),4,h-5);
}
async function runBacktest(){try{const d=await api(`/api/backtest?asset_class=${$("asset").value}&symbol=${encodeURIComponent($("symbol").value)}&interval=${$("interval").value}&fee_bps=${$("fee").value}&slippage_bps=${$("slippage").value}`);$("bt-equity").textContent="$"+money(d.final_equity);$("bt-return").textContent=d.return_pct+"%";$("bt-return").className=d.return_pct>=0?"positive":"negative";$("bt-trades").textContent=d.closed_trades;$("bt-note").textContent=d.note+" Events: "+d.trade_events.length+". Generated prices only."}catch(e){toast(e.message)}}
async function loadPaper(){try{const d=await api("/api/paper/portfolio");$("paper-equity").textContent="$"+money(d.total_equity);$("paper-cash").textContent="$"+money(d.cash);const positions=Object.entries(d.positions);$("positions").innerHTML=positions.length?positions.map(([s,p])=>`<p><b>${s}</b> · ${p.quantity.toFixed(5)} units · value $${money(p.market_value)} · P/L $${money(p.unrealized_pnl)}</p>`).join(""):"No positions yet."; $("trades").innerHTML=d.trades.map(t=>`<tr><td>${new Date(t.time).toLocaleString()}</td><td>${t.symbol}</td><td class="${t.side==="BUY"?"positive":"negative"}">${t.side}</td><td>${t.quantity}</td><td>${fmt(t.price)}</td></tr>`).join("")||'<tr><td colspan="5">No trades yet</td></tr>'}catch(e){toast(e.message)}}
async function placeOrder(){try{const payload={symbol:$("order-symbol").value,side:$("order-side").value,quantity:Number($("order-qty").value)};await api("/api/paper/order",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});toast("Paper order recorded");loadPaper()}catch(e){toast(e.message)}}
async function resetPaper(){if(!confirm("Reset the simulated paper account to $10,000?"))return;await api("/api/paper/reset",{method:"POST"});loadPaper();toast("Paper account reset")}
async function calcRisk(){try{const q=new URLSearchParams({equity:$("equity").value,risk_pct:$("risk-pct").value,entry:$("entry").value,stop:$("stop-price").value});const d=await api("/api/risk?"+q);$("risk-budget").textContent="$"+money(d.risk_budget);$("risk-qty").textContent=d.quantity;$("risk-notional").textContent="$"+money(d.notional);$("risk-note").textContent=d.note}catch(e){toast(e.message)}}
document.querySelectorAll(".tab").forEach(b=>b.addEventListener("click",()=>{document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("active",x===b));document.querySelectorAll(".page").forEach(x=>x.classList.toggle("active",x.id===b.dataset.tab));if(b.dataset.tab==="paper")loadPaper()}));
$("asset").addEventListener("change",fillSymbols);$("symbol").addEventListener("change",loadMarket);$("interval").addEventListener("change",loadMarket);
$("run-backtest").addEventListener("click",runBacktest);$("place-order").addEventListener("click",placeOrder);$("reset-paper").addEventListener("click",resetPaper);$("calc-risk").addEventListener("click",calcRisk);
window.addEventListener("resize",()=>{if(current)drawChart(current.candles)});
fillSymbols();loadPaper();calcRisk();
