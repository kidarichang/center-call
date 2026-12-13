const { chromium } = require('playwright');
const fs=require('fs');
const kws=fs.readFileSync(process.argv[2],'utf8').split('\n').map(s=>s.trim()).filter(Boolean);
const mobile=process.argv[4]==='m';
(async()=>{
 const b=await chromium.launch({proxy:{server:process.env.HTTPS_PROXY}});
 const ctx=await b.newContext(mobile?{viewport:{width:390,height:844},userAgent:'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1',isMobile:true}:{viewport:{width:1400,height:900},userAgent:'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36'});
 const res=[];
 for(const [i,k] of kws.entries()){
  const p=await ctx.newPage();
  try{
   const base=mobile?'https://m.search.naver.com/search.naver?where=m&query=':'https://search.naver.com/search.naver?where=nexearch&query=';
   await p.goto(base+encodeURIComponent(k),{waitUntil:'domcontentloaded',timeout:30000});
   await p.waitForTimeout(1500);
   const r=await p.evaluate(()=>{
     const kids=[...document.querySelectorAll('#main_pack > *, #ct > *')];
     const items=[];
     document.querySelectorAll('a[data-heatmap-target="articleSourceJSX_title"]').forEach(a=>{
       let el=a, art=null;
       for(let d=0; d<12 && el; d++){ el=el.parentElement; if(!el) break;
         art=[...el.querySelectorAll('a[href]')].find(x=>/(cafe|blog)\.naver\.com\/[\w-]+\/\d+|in\.naver\.com|kin\.naver\.com|post\.naver\.com/.test(x.href) && x.innerText.trim().length>5 && x.getAttribute('data-heatmap-target')!=='articleSourceJSX_createdDate');
         if(art) break; }
       const bi=kids.findIndex(k=>k.contains(a));
       const ad=/ader\.naver\.com/.test(a.href)||(art&&/ader\.naver\.com/.test(art.href));
       let dd="";{let c=a;for(let j=0;j<8&&c;j++){c=c.parentElement;if(c){const e=c.querySelector('[data-heatmap-target="articleSourceJSX_createdDate"]');if(e){dd=e.innerText.replace("새 창 열림","").trim();break;}}}}
       items.push({bi,date:dd,src:a.innerText.replace('새 창 열림','').trim(),srcUrl:a.href,title:art?art.innerText.replace('새 창 열림','').trim().split('\n')[0]:'',url:art?art.href.split('?')[0]:'',ad});
     });
     return items;
   });
   res.push({kw:k,items:r});
   console.error(i,k,r.length);
  }catch(e){res.push({kw:k,items:[],err:String(e)});console.error(i,k,'ERR')}
  await p.close();
  if(mobile) await new Promise(r=>setTimeout(r,1500));
 }
 fs.writeFileSync(process.argv[3],JSON.stringify(res));
 await b.close();
})();
