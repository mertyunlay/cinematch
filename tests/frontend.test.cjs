const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

test('original summary notice is shown only for untranslated Turkish summaries',()=>{
 const h=harness();h.context.fixture={...movie('Example'),overview_en:'Original summary',overview_tr:''};
 h.run('currentLang="tr";renderTargetMovie(fixture);openModal(fixture)');
 for(const id of ['targetTranslationNotice','modalTranslationNotice']){
  assert.equal(h.document.getElementById(id).classList.contains('hidden'),false);
  assert.match(h.document.getElementById(id).textContent,/özgün özet/);
 }
 h.context.fixture.overview_tr='Türkçe özet.';h.run('renderTargetMovie(fixture)');
 assert.equal(h.document.getElementById('targetTranslationNotice').classList.contains('hidden'),true);
 h.run('currentLang="en";openModal(fixture)');
 assert.equal(h.document.getElementById('modalTranslationNotice').classList.contains('hidden'),true);
 h.context.fixture.overview_en='';h.context.fixture.overview='';h.context.fixture.overview_tr='';
 h.run('currentLang="tr";renderTargetMovie(fixture)');
 assert.equal(h.document.getElementById('targetTranslationNotice').classList.contains('hidden'),true);
});

test('blank catalog summaries show the missing-description label without a translation notice',()=>{
 const h=harness();h.context.fixture={...movie('Missing'),overview:'  ',overview_en:'\n',overview_tr:'\t',plot:'N/A'};
 h.run('currentLang="tr";renderTargetMovie(fixture)');
 assert.equal(h.document.getElementById('targetOverview').textContent,'Bu film için konu açıklaması bulunmamaktadır.');
 assert.equal(h.document.getElementById('targetTranslationNotice').classList.contains('hidden'),true);
});

class Element {
  constructor(tag='div', document) { this.tagName=tag.toUpperCase(); this.ownerDocument=document; this.children=[]; this.attributes={}; this.listeners={}; this.style={}; this.value=''; this.disabled=false; this._text=''; this._html=''; const values=new Set(); this.classList={add:(...xs)=>xs.forEach(x=>values.add(x)),remove:(...xs)=>xs.forEach(x=>values.delete(x)),contains:x=>values.has(x),toggle:(x,on)=>{if(on===undefined)on=!values.has(x);on?values.add(x):values.delete(x);return on;}}; }
  set className(x){ this.attributes.class=x; x.split(/\s+/).filter(Boolean).forEach(x=>this.classList.add(x)); }
  get className(){return this.attributes.class||'';}
  set textContent(x){this._text=String(x??'');this.children=[];this._html='';}
  get textContent(){return this._text+this.children.map(x=>x.textContent).join('');}
  set innerHTML(x){this._html=x;this._text='';this.children=[]; const stack=[this]; for(const token of x.match(/<[^>]*>|[^<]+/g)||[]){if(token.startsWith('</')){if(stack.length>1)stack.pop();}else if(token.startsWith('<')){const tag=token.match(/^<([\w-]+)/)?.[1];if(!tag)continue;const el=new Element(tag,this.ownerDocument);for(const a of token.matchAll(/([\w-]+)="([^"]*)"/g)){if(a[1]==='class')el.className=a[2];else el.setAttribute(a[1],a[2]);}stack.at(-1).appendChild(el);if(!['img','input','br','hr'].includes(tag))stack.push(el);}else{stack.at(-1)._text+=token;}} }
  get innerHTML(){return this._html;}
  set id(x){this.setAttribute('id',x);} get id(){return this.getAttribute('id')||'';}
  setAttribute(k,v){this.attributes[k]=String(v);if(k==='id')this.ownerDocument.elements.set(String(v),this);}
  getAttribute(k){return this.attributes[k]??null;}
  removeAttribute(k){delete this.attributes[k];}
  appendChild(x){x.parentNode=this;this.children.push(x);return x;}
  append(...xs){xs.forEach(x=>this.appendChild(x));}
  replaceChildren(...xs){this.textContent='';this.append(...xs);}
  addEventListener(k,f){(this.listeners[k]??=[]).push(f);}
  dispatch(k,values={}){const e={target:this,key:'',preventDefault(){this.defaultPrevented=true;},stopPropagation(){},...values};for(const f of this.listeners[k]||[])f(e);return e;}
  contains(x){return x===this||this.children.some(c=>c.contains(x));}
  matches(s){if(s.startsWith('.'))return this.classList.contains(s.slice(1));if(s.startsWith('#'))return this.id===s.slice(1);if(/^[a-z]+$/.test(s))return this.tagName===s.toUpperCase();if(s==='[tabindex="0"]')return this.getAttribute('tabindex')==='0';return false;}
  querySelectorAll(s){const selectors=s.split(',').map(x=>x.trim());const result=[];for(const c of this.children){if(selectors.some(s=>c.matches(s)))result.push(c);result.push(...c.querySelectorAll(s));}return result;}
  querySelector(s){return this.querySelectorAll(s)[0]||null;}
  focus(){this.ownerDocument.activeElement=this;}
  scrollIntoView(){}
}
function harness(){
 const document={elements:new Map(),listeners:{},getElementById(id){if(!this.elements.has(id)){const e=new Element(['modalRecommendBtn','modalCloseBtnText','searchBtn'].includes(id)?'button':'div',this);e.id=id;if(['targetSection','resultsSection','loadingState','movieModal','autocompleteDropdown','toastNotification'].includes(id))e.classList.add('hidden');}return this.elements.get(id);},createElement(tag){return new Element(tag,this);},addEventListener(k,f){(this.listeners[k]??=[]).push(f);},querySelectorAll(s){return [...this.elements.values()].filter(e=>e.matches(s));},querySelector(s){return this.querySelectorAll(s)[0]||null;},dispatch(k,e={}){for(const f of this.listeners[k]||[])f(e);}};
 document.documentElement=new Element('html',document); document.body=new Element('body',document);
 const timers=new Map();let timer=0; const pending=[];
 const context=vm.createContext({document,console,URL,URLSearchParams,AbortController,localStorage:{getItem:()=> 'en',setItem(){}},window:{scrollTo(){},addEventListener(){}},setTimeout(f){timers.set(++timer,f);return timer;},clearTimeout(id){timers.delete(id);},fetch(url,options={}){return new Promise((resolve,reject)=>pending.push({url,options,resolve,reject}));}});
 vm.runInContext(fs.readFileSync('static/js/app.js','utf8'),context);
 return {document,context,pending,run:x=>vm.runInContext(x,context),flushTimers(){const ts=[...timers.values()];timers.clear();ts.forEach(f=>f());},init(){document.dispatch('DOMContentLoaded');},response(i,data,ok=true){pending[i].resolve({ok,json:async()=>data});}};
}
const movie=(title,id=1)=>({id,title,year:2000,director:'Director',genres:'Drama',overview:'Plot',poster:'https://m.media-amazon.com/a.jpg',vote_average:8});
const recommendation=(title,id)=>({target:movie(title,id),recommendations:[],meta:{}});
const tick=()=>new Promise(resolve=>setImmediate(resolve));

test('latest recommendation alone controls rendering, loading and errors',async()=>{
 const h=harness();const a=h.run("triggerRecommendation('Old')");const b=h.run("triggerRecommendation('New')");
 assert.equal(h.pending[0].options.signal?.aborted,true);
 h.response(0,{detail:'Old error'},false);await a;
 assert.equal(h.document.getElementById('loadingState').classList.contains('hidden'),false);
 assert.equal(h.document.getElementById('toastNotification').classList.contains('hidden'),true);
 h.response(1,recommendation('New',2));await b;
 assert.equal(h.document.getElementById('targetTitle').textContent,'New');
});
test('late success cannot revive results after home reset',async()=>{
 const h=harness();const a=h.run("triggerRecommendation('Old')");h.run('resetToHome()');h.response(0,recommendation('Old'));await a;
 assert.equal(h.document.getElementById('targetSection').classList.contains('hidden'),true);
 assert.equal(h.document.getElementById('loadingState').classList.contains('hidden'),true);
});
test('card quote and injection text stays inert, recommends by identity',()=>{
 const h=harness();const m=movie('The "Film"\'s <img src=x onerror=alert(1)>',73);m.director='<script>oops</script>';m.poster='javascript:alert(1)';h.context.fixture=m;
 const card=h.run('createMovieCard(fixture)');assert.equal(card.querySelector('.card-title').textContent,m.title);assert.equal(card.querySelectorAll('script').length,0);
 assert.equal(card.querySelectorAll('img').length,1);
 assert.equal(card.querySelector('.card-poster').src.startsWith('https://images.unsplash.com/'),true);
 card.querySelector('.card-action-btn').dispatch('click');assert.equal(new URL(h.pending[0].url,'https://local').searchParams.get('movie_id'),'73');
});
test('poster URL allowlist rejects lookalikes and fallback stops error loops',()=>{
 const h=harness();for(const url of ['javascript:alert(1)','http://m.media-amazon.com/a','https://m.media-amazon.com.evil.test/a','https://evil.test/a','https://user@m.media-amazon.com/a'])assert.match(h.run(`getHighResPoster(${JSON.stringify(url)})`),/^https:\/\/images.unsplash.com\//);
 const card=h.run('createMovieCard({title:"A",poster:"https://m.media-amazon.com/a"})');const img=card.querySelector('.card-poster');img.onerror();assert.equal(img.onerror,null);
});
test('same-title autocomplete options use their IDs and typed editing clears selection',async()=>{
 const h=harness();h.context.options=[movie('Same',11),{...movie('Same',22),year:2020}];h.run('renderAutocomplete(options)');const items=h.document.getElementById('autocompleteDropdown').children;
 assert.match(items[1].textContent,/2020/);items[1].dispatch('click');assert.equal(new URL(h.pending[0].url,'https://local').searchParams.get('movie_id'),'22');
 h.response(0,recommendation('Same',22));await tick();h.run("setRecommendMode('konu_odakli')");assert.equal(new URL(h.pending[1].url,'https://local').searchParams.get('movie_id'),'22');
 h.run("handleAutocompleteInput({target:{value:'Different'}}); triggerRecommendation('Different')");assert.equal(new URL(h.pending[2].url,'https://local').searchParams.has('movie_id'),false);
});
test('autocomplete response cannot reopen after reset or newer input',async()=>{
 const h=harness();h.run("searchInput.value='Old';handleAutocompleteInput({target:searchInput})");h.flushTimers();h.run("searchInput.value='New';handleAutocompleteInput({target:searchInput})");h.flushTimers();h.response(0,{results:[movie('Old')]});await tick();assert.equal(h.document.getElementById('autocompleteDropdown').classList.contains('hidden'),true);
 h.run('resetToHome()');h.response(1,{results:[movie('New')]});await tick();assert.equal(h.document.getElementById('autocompleteDropdown').classList.contains('hidden'),true);
});
test('popular reset starts a new request and excludes stale page',async()=>{
 const h=harness();const a=h.run('loadPopularMovies(true)');const b=h.run('loadPopularMovies(true)');assert.equal(h.pending.length,2);h.response(0,{results:[movie('Old')],next_offset:20,has_more:true});await a;assert.equal(h.document.getElementById('popularGrid').children.length,0);h.response(1,{results:[movie('New')],next_offset:1,has_more:false});await b;assert.equal(h.document.getElementById('popularGrid').children[0].querySelector('.card-title').textContent,'New');
});
test('modal Escape and focus trap restore the launching control',()=>{
 const h=harness();h.init();const launcher=h.document.createElement('button');launcher.focus();const modal=h.document.getElementById('movieModal');const close=h.document.createElement('button');close.className='modal-close-btn';modal.appendChild(close);modal.appendChild(h.document.getElementById('modalRecommendBtn'));modal.appendChild(h.document.getElementById('modalCloseBtnText'));h.context.fixture=movie('A');h.run('openModal(fixture)');assert.equal(h.document.activeElement,close);
 h.document.getElementById('modalCloseBtnText').focus();h.document.dispatch('keydown',{key:'Tab',shiftKey:false,preventDefault(){}});assert.equal(h.document.activeElement,close);
 h.document.dispatch('keydown',{key:'Escape',preventDefault(){}});assert.equal(modal.classList.contains('hidden'),true);assert.equal(h.document.activeElement,launcher);
});
test('search button repeats the selected identity and ArrowUp starts at the last option',async()=>{
 const h=harness();h.init();const request=h.run("triggerRecommendation('Same',22)");h.response(1,recommendation('Same',22));await request;
 h.document.getElementById('searchBtn').dispatch('click');assert.equal(new URL(h.pending[2].url,'https://local').searchParams.get('movie_id'),'22');
 h.context.options=[movie('Same',11),movie('Same',22),movie('Same',33)];h.run('renderAutocomplete(options)');h.document.getElementById('searchInput').dispatch('keydown',{key:'ArrowUp'});h.document.getElementById('searchInput').dispatch('keydown',{key:'Enter'});assert.equal(new URL(h.pending[3].url,'https://local').searchParams.get('movie_id'),'33');
});

test('language switch refetches recommendation, popular and modal and discards old language',async()=>{
 const h=harness();const first=h.run("triggerRecommendation('Same',22)");h.context.fixture=movie('Modal',33);h.run('openModal(fixture);setLanguage("tr")');
 assert.deepEqual(h.pending.map(x=>new URL(x.url,'https://local').pathname),['/api/recommend','/api/recommend','/api/popular','/api/movie']);
 assert.equal(new URL(h.pending[1].url,'https://local').searchParams.get('movie_id'),'22');assert.ok(h.pending.slice(1).every(x=>new URL(x.url,'https://local').searchParams.get('lang')==='tr'));
 h.response(0,recommendation('Old English',22));await first;assert.equal(h.document.getElementById('targetSection').classList.contains('hidden'),true);
 h.response(1,{...recommendation('Same',22),target:{...movie('Same',22),overview:'Yeni Türkçe konu'}});h.response(2,{results:[{...movie('Popüler'),overview:'Konu'}],next_offset:1,has_more:false});h.response(3,{movie:{...movie('Modal',33),overview:'Türkçe modal'}});await tick();assert.equal(h.document.getElementById('targetOverview').textContent,'Yeni Türkçe konu');assert.equal(h.document.getElementById('modalPlot').textContent,'Türkçe modal');
 h.run('setLanguage("en");closeModal()');const modalRequest=h.pending.findLastIndex(x=>x.url.startsWith('/api/movie'));h.response(modalRequest,{movie:{...movie('Late modal',33),overview:'Late'}});await tick();assert.equal(h.document.getElementById('movieModal').classList.contains('hidden'),true);
 assert.ok(h.pending.every(x=>x.url.startsWith('/api/')));
});

test('all movie metadata is text and unsafe autocomplete images fall back',()=>{
 const h=harness();h.context.fixture={...movie('<img src=x onerror="alert(1)">',4),director:'<script>alert(1)</script>',genres:'<svg onload="alert(1)">',vote_average:'<iframe>',poster:'https://m.media-amazon.com.evil.test/a'};const card=h.run('createMovieCard(fixture)');assert.equal(card.querySelector('.card-title').textContent,h.context.fixture.title);assert.equal(card.querySelector('.card-director').textContent,'<script>alert(1)</script> (2000)');assert.equal(card.querySelectorAll('img').length,1);assert.equal(card.querySelectorAll('script').length,0);assert.equal(card.querySelector('.genre-pill').textContent,h.context.fixture.genres);
 h.run('renderAutocomplete([fixture])');const option=h.document.getElementById('autocompleteDropdown').children[0];assert.equal(option.querySelector('.auto-meta').textContent,'<script>alert(1)</script> • <svg onload="alert(1)">');assert.equal(option.querySelectorAll('img').length,1);assert.match(option.querySelector('.auto-poster').src,/^https:\/\/images.unsplash.com\//);
});
test('approved HTTPS poster CDNs remain usable',()=>{
 const h=harness();for(const url of ['https://m.media-amazon.com/a.jpg','https://images-na.ssl-images-amazon.com/a.jpg','https://ia.media-imdb.com/a.jpg'])assert.equal(h.run(`getHighResPoster(${JSON.stringify(url)})`),url);
 assert.equal(h.run('getHighResPoster("https://m.media-amazon.com/images/a._V1_SX300.jpg")'),'https://m.media-amazon.com/images/a._V1_SX800.jpg');
});
for (const submit of ['button', 'Enter']) {
 test(`editing search text prevents a pending response from restoring its ID before ${submit} submit`, async () => {
  const h = harness();
  h.init();
  const oldRequest = h.run("triggerRecommendation('Old', 11)");
  const input = h.document.getElementById('searchInput');
  input.value = 'Different';
  input.dispatch('input');
  h.response(1, recommendation('Old', 11));
  await oldRequest;
  if (submit === 'button') h.document.getElementById('searchBtn').dispatch('click');
  else input.dispatch('keydown', { key: 'Enter' });
  const query = new URL(h.pending[2].url, 'https://local').searchParams;
  assert.equal(query.get('title'), 'Different');
  assert.equal(query.has('movie_id'), false);
  assert.equal(h.document.getElementById('targetSection').classList.contains('hidden'), true);
 });
}
