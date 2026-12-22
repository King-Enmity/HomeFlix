const $=(s,p=document)=>p.querySelector(s), app=$('#app'), dlg=$('#details'), content=$('#detailcontent');
const loginMarkup=app.innerHTML;
let user=null, config={}, current='home', generation=0, timer=null, player=null, playingItem=null, lastProgress=0, playerReady=false;
const E=(tag,attrs={},...children)=>{const e=document.createElement(tag);for(const [k,v] of Object.entries(attrs)){if(k==='class')e.className=v;else if(k==='on')for(const [ev,fn] of Object.entries(v))e.addEventListener(ev,fn);else if(v!==undefined)e.setAttribute(k,v)}for(const c of children.flat())if(c!==null&&c!==undefined)e.append(c instanceof Node?c:document.createTextNode(String(c)));return e};
async function api(path,data){const r=await fetch('/api/'+path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});let v;try{v=await r.json()}catch{v={error:'Invalid server response.'}}if(!r.ok)throw Error(v.error||'Request failed');return v}
function toast(msg){const t=$('#toast');t.textContent=msg;t.hidden=false;clearTimeout(timer);timer=setTimeout(()=>t.hidden=true,4500)}
function jfUrl(id){const base=location.protocol+'//'+location.hostname+':'+(config.port||8096);return base+'/web/index.html'+(id?'#!/details?id='+encodeURIComponent(id):'')}
function loginScreen(){user=null;app.classList.remove('consumer-home');$('#nav').hidden=true;$('#account').hidden=true;app.innerHTML=loginMarkup;$('#setup').href=jfUrl();$('#login').onsubmit=async ev=>{ev.preventDefault();const f=new FormData(ev.target),b=$('button',ev.target);b.disabled=true;try{await api('login',Object.fromEntries(f));await start()}catch(e){$('#loginerror').textContent=e.message==='Upstream service rejected the request.'?'Sign-in failed. Check username and password, or finish Jellyfin setup.':e.message}finally{b.disabled=false}}}
function fallback(image){image.addEventListener('error',()=>image.remove());return image}
function button(label,fn,cls=''){return E('button',{class:cls,on:{click:fn}},label)}
function image(src,alt=''){return fallback(E('img',{src,alt,loading:'lazy'}))}
function progressPercent(item){const u=item.UserData||{};const percent=Number(u.PlayedPercentage??(item.RunTimeTicks?100*(u.PlaybackPositionTicks||0)/item.RunTimeTicks:0));return Number.isFinite(percent)?Math.min(100,Math.max(0,percent)):0}
function titleOf(item){return item.SeriesName||item.Name||item.title||'Untitled'}
function metadata(item){return [item.ProductionYear,item.OfficialRating,item.Type==='Series'?'Series':item.RunTimeTicks?Math.round(item.RunTimeTicks/600000000)+' min':null].filter(Boolean)}
function poster(item,discovery=false,resume=false){
 const title=titleOf(item),src=discovery?item.image:'/api/image/'+item.Id+(resume&&item.BackdropImageTags?.length?'?type=backdrop':''),percent=progressPercent(item);
 const subtitle=discovery?(item.source==='seerr'?[item.year,item.mediaType==='movie'?'Film':'Series'].filter(Boolean).join(' · '):item.source==='archive'?'Internet Archive':'YouTube'):resume&&item.Type==='Episode'?'S'+(item.ParentIndexNumber||0)+' · E'+(item.IndexNumber||0)+' — '+item.Name:(metadata(item).join(' · ')||item.Type||'');
 return E('button',{class:'tile'+(resume?' resume-tile':''),'aria-label':(resume?'Resume ':'View ')+title,on:{click:()=>discovery?(item.source==='seerr'?requestDetail(item):sourceDetail(item)):resume?play(item):detail(item.Id)}},E('div',{class:'poster'},E('span',{},title[0]),src?image(src,''):null,E('span',{class:'tile-action','aria-hidden':'true'},resume?'▶':'＋'),percent>0&&percent<100?E('div',{class:'watch-progress',role:'progressbar','aria-label':'Watched','aria-valuemin':'0','aria-valuemax':'100','aria-valuenow':Math.round(percent)},E('div',{style:'width:'+percent+'%'})):null),E('strong',{},title),E('small',{},subtitle));
}
function section(title,items,resume=false){
 if(!items.length)return null;
 const shelf=E('div',{class:'shelf'+(resume?' resume-shelf':''),on:{keydown:e=>{if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;const cards=[...shelf.children],index=cards.indexOf(document.activeElement);if(index<0)return;e.preventDefault();const n=e.key==='Home'?0:e.key==='End'?cards.length-1:Math.max(0,Math.min(cards.length-1,index+(e.key==='ArrowRight'?1:-1)));cards[n].focus();cards[n].scrollIntoView({block:'nearest',inline:'nearest'});}}},items.map(x=>poster(x,false,resume)));
 const prev=E('button',{'aria-label':'Scroll '+title+' left',class:'shelf-arrow',on:{click:()=>shelf.scrollBy({left:-shelf.clientWidth*.85,behavior:'smooth'})}},'‹'),next=E('button',{'aria-label':'Scroll '+title+' right',class:'shelf-arrow',on:{click:()=>shelf.scrollBy({left:shelf.clientWidth*.85,behavior:'smooth'})}},'›');
 return E('section',{class:'media-section','aria-label':title},E('div',{class:'section-title'},E('h2',{},title),E('div',{class:'shelf-controls'},prev,next)),shelf);
}
function homeHero(featured){
 const hasBackdrop=featured?.BackdropImageTags?.length;
 return E('section',{class:'hero cinema-hero'+(hasBackdrop?' has-backdrop':''),'aria-label':'Featured title'},
 featured?E('img',{class:hasBackdrop?'backdrop':'featured-poster',src:'/api/image/'+featured.Id+(hasBackdrop?'?type=backdrop':''),alt:'',on:{error:e=>e.target.remove()}}):null,
 E('div',{class:'hero-copy'},E('p',{class:'kicker'},featured?'FEATURED FROM YOUR LIBRARY':'YOUR PERSONAL CINEMA'),E('h1',{},featured?featured.Name:'Make movie night yours.'),
 featured?E('div',{class:'hero-meta'},metadata(featured).map(v=>E('span',{},v))):null,
 E('p',{class:'hero-description'},featured?(featured.Overview||'Ready to watch in your personal collection.'):'Everything you love, in one place. Discover, collect and watch on your own terms.'),
 featured?.Genres?.length?E('p',{class:'hero-genres'},featured.Genres.slice(0,3).join('  ·  ')):null,
 E('div',{class:'hero-actions'},button(featured?(featured.Type==='Series'?'Browse episodes':progressPercent(featured)>0?'▶ Resume':'▶ Watch now'):'Explore media',()=>featured?(featured.Type==='Series'?detail(featured.Id):play(featured)):setView('discover'),'primary'),featured?button('Title details',()=>detail(featured.Id),'hero-secondary'):user.admin?button('Set up library',()=>setView('setup'),'hero-secondary'):null)));
}
function notice(title,msg){return E('div',{class:'empty'},E('strong',{},title),E('p',{},msg))}
function setView(view){current=view;location.hash=view;for(const b of document.querySelectorAll('header button[data-view]')){b.classList.toggle('active',b.dataset.view===view);if(b.dataset.view===view)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}$('#adminmenu').open=false;app.classList.toggle('consumer-home',view==='home');render()}
async function start(){user=await api('me');$('#nav').hidden=false;$('#account').hidden=false;$('#adminmenu').hidden=!user.admin;$('#jobsnav').hidden=!user.admin;$('#setupnav').hidden=!user.admin;$('#username').textContent=user.name;const route=location.hash.slice(1);let pending=false;if(user.admin){try{pending=!(await api('onboarding')).finished}catch{}}setView(pending?'setup':['movies','tv','videos','discover','jobs','setup'].includes(route)?route:'home')}
async function render(){const g=++generation;app.replaceChildren(E('p',{},'Loading…'));try{
if(current==='home'){const [data,resumeData]=await Promise.all([api('items?limit=100'),api('resume').catch(()=>({Items:[]}))]);if(g!==generation)return;const items=data.Items||[],resume=resumeData.Items||[],featured=items.find(i=>i.BackdropImageTags?.length)||items[0];
app.replaceChildren(homeHero(featured),E('div',{class:'home-shelves'},...[section('Continue watching',resume,true),section('Recently added',items.slice(0,20)),section('Films',items.filter(i=>i.Type==='Movie').slice(0,20)),section('Series',items.filter(i=>i.Type==='Series').slice(0,20)),section('Videos',items.filter(i=>i.Type==='Video').slice(0,20))].filter(Boolean)));
if(!items.length)app.append(notice('Your library is empty',user.admin?'Open Manage → Setup to connect your media folders and scan your library.':'Ask your library administrator to add media.'));return}
if(['movies','tv','videos'].includes(current)){const type={movies:'Movie',tv:'Series',videos:'Video'}[current];const title={movies:'Films',tv:'Series',videos:'Videos'}[current];const input=E('input',{placeholder:'Search '+title.toLowerCase()+'…',type:'search'}),results=E('div',{class:'grid'}),form=E('form',{class:'toolbar'},E('label',{},'Search your library',input),E('button',{class:'primary',type:'submit'},'Search'));app.replaceChildren(E('h1',{},title),form,results);let request=0;const load=async()=>{const r=++request;try{const v=await api('items?type='+type+'&limit=200&q='+encodeURIComponent(input.value));if(g!==generation||r!==request)return;results.replaceChildren(...(v.Items||[]).map(x=>poster(x)));if(!v.Items?.length)results.append(notice('Nothing found','Try another search or add media.'))}catch(e){results.replaceChildren(notice('Unable to load',e.message))}};form.onsubmit=e=>{e.preventDefault();load()};load();return}
if(current==='discover'){discover();return}
if(current==='jobs'){await jobs(g);return}
if(current==='setup'){await setup(g);return}
}catch(e){if(g===generation)app.replaceChildren(notice('Unable to load',e.message),button('Try again',render))}}
function discover(){const query=E('input',{type:'search',placeholder:'A movie, series, or video title',required:''}),source=E('select',{},user.admin?E('option',{value:'seerr'},'Movies & TV · Seerr'):null,E('option',{value:'archive'},'Internet Archive'),E('option',{value:'youtube'},'YouTube')),results=E('div',{class:'grid discovery'}),status=E('p',{}),form=E('form',{class:'toolbar'},E('label',{},'Search',query),E('label',{},'Source',source),E('button',{class:'primary',type:'submit'},'Find videos'));app.replaceChildren(E('h1',{},'Discover'),E('p',{},'Find movies and series with Seerr, and videos from authorized sources.'),form,status,results,E('div',{class:'toolbar'},button('Open Seerr requests ↗',()=>window.open(portUrl(config.seerrPort||5055),'_blank','noopener'))));let r=0;form.onsubmit=async e=>{e.preventDefault();let n=++r;status.textContent='Searching…';results.replaceChildren();try{const v=await api('discover?source='+source.value+'&q='+encodeURIComponent(query.value));if(n!==r)return;status.textContent=v.length+' results';results.replaceChildren(...v.map(x=>poster(x,true)));if(!v.length)results.append(notice('No matches','Try a different title or source.'))}catch(e){status.textContent=e.message}};if(user.admin){app.append(E('div',{class:'section-title'},E('h2',{},'Import a known video'),button('Enter video ID',()=>{const s=prompt('Source: archive or youtube','archive');if(!['archive','youtube'].includes(s))return;const id=prompt(s==='archive'?'Internet Archive item identifier':'YouTube video ID (11 characters)');if(id)sourceDetail({source:s,id,title:'',url:s==='archive'?'https://archive.org/details/'+encodeURIComponent(id):'https://www.youtube.com/watch?v='+encodeURIComponent(id)})}))) }}
function portUrl(port){return location.protocol+'//'+location.hostname+':'+port}
async function jobs(g){
 if(!user.admin){app.replaceChildren(notice('Administrator access required','Ask your administrator to manage downloads.'));return}
 const [v,arr]=await Promise.all([api('jobs'),api('arr-queue')]);if(g!==generation)return;
 const row=(title,source,message,status)=>E('div',{class:'job'},E('div',{},E('strong',{},title),E('p',{},source)),E('p',{},message),E('span',{class:'status '+status},status));
 app.replaceChildren(E('h1',{},'Downloads'),E('p',{},'Track movie, TV and video imports across your stack.'),E('div',{class:'toolbar'},button('Refresh queue',render),button('Scan library',async()=>{try{await api('refresh',{});toast('Library scan requested.')}catch(e){toast(e.message)}},'primary')));
 for(const service of arr){app.append(E('h2',{},service.service==='sonarr'?'Sonarr · Series':'Radarr · Films'),E('div',{class:'jobs'},service.error?notice('Queue unavailable',service.error):service.items.length?service.items.map(j=>row(j.title,service.service,j.size>0?Math.round(100*(1-j.left/j.size))+'% · '+j.message:j.message,j.status)):notice('No active downloads','Requests and active imports appear here.')))}
 app.append(E('h2',{},'Video imports'),E('div',{class:'jobs'},v.length?v.map(j=>row(j.title,j.source+' · '+j.category,j.message,j.status)):notice('Nothing in the queue','Discover an authorized video to start.')));
}
let wizardStep=null;
const setupSteps=[
 ['jellyfin','Jellyfin','Account and local libraries',[
  'Open Jellyfin, select your language, choose a server name, and create a local administrator username and password. No cloud account is required.',
  'Complete the first-run wizard. You can skip its library creation and add the default folders below.',
  'HomeFlix uses your Jellyfin account. Add household users in Jellyfin Dashboard → Users.'
 ]],
 ['nas','NAS library','Existing media',[
  'Attach an existing NAS share or mounted folder. Jellyfin reads it at /nas/media without copying or modifying your movies.',
  'Choose a folder and library type below, then ask Jellyfin to add and scan it. This step is optional.'
 ]],
 ['qbittorrent','qBittorrent','Download client',[
  'Open qBittorrent. The initial username is admin; run the command below to find the temporary password.',
  'Go to Tools → Options → Web UI and choose a permanent username and password. Save and sign in again.',
  'Go to Tools → Options → Downloads and set the default save path below; optionally use /data/downloads/incomplete for incomplete files.'
 ],[['Initial password command','docker compose logs qbittorrent'],['Save path','/data/downloads']]],
 ['sonarr','Sonarr','TV management',[
  'Open Sonarr and create a local username and password using Forms authentication. Keep authentication enabled.',
  'Settings → Media Management → Root Folders: add the TV root below. Review Settings → Profiles for your preferred quality.',
  'Settings → Download Clients → + → qBittorrent: enter the host, port, username/password you created, and tv category. Test and Save.',
  'Settings → General → Security: copy the API key and connect HomeFlix below.'
 ],[['TV root','/data/media/tv'],['Download client hostname','qbittorrent'],['Category','tv']]],
 ['radarr','Radarr','Movie management',[
  'Open Radarr and create a local username and password using Forms authentication.',
  'Settings → Media Management → Root Folders: add the movie root below. Choose your quality profile.',
  'Settings → Download Clients → + → qBittorrent: enter the host, port and login from qBittorrent. Use the movies category, Test and Save.',
  'Settings → General → Security: copy the API key and connect HomeFlix below.'
 ],[['Movie root','/data/media/movies'],['Download client hostname','qbittorrent'],['Category','movies']]],
 ['prowlarr','Prowlarr','Source management',[
  'Open Prowlarr and create a local Forms authentication username/password.',
  'Settings → Apps: add Sonarr and Radarr using their internal URLs and each app’s API key. Test and Save each.',
  'Configure only authorized indexers. Account and API credentials, if required, come from your chosen providers.',
  'Settings → General → Security: copy the Prowlarr API key and connect HomeFlix below.'
 ],[['Prowlarr server','http://prowlarr:9696'],['Sonarr server','http://sonarr:8989'],['Radarr server','http://radarr:7878']]],
 ['seerr','Seerr','Discovery and requests',[
  'Open Seerr. Choose Jellyfin as your media server. Enter jellyfin in the Jellyfin URL field (http:// is already shown), port 8096, SSL off, URL Base blank, then sign in with your Jellyfin administrator account. Enter your email if requested; no external streaming account is needed.',
  'Enable and sync your movie and TV libraries. Household users can use their own Jellyfin account if Seerr allows them.',
  'Settings → Services: add Radarr and Sonarr, mark each Default, enter the hostname, port and API key. Test, select the quality profile and root folder, and Save.',
  'Settings → General: copy Seerr’s API key and connect HomeFlix below.'
 ],[['Jellyfin URL field','jellyfin'],['Jellyfin port','8096'],['Sonarr host / port','sonarr / 8989'],['Radarr host / port','radarr / 7878'],['Movie root','/data/media/movies'],['TV root','/data/media/tv']]],
 ['bazarr','Bazarr','Optional subtitles',[
  'Open Bazarr and enable authentication under Settings → General. Create local credentials.',
  'In Settings → Sonarr and Radarr, enter the internal hosts, ports and API keys. Test and Save.',
  'For Jellyfin subtitle refresh, create a named API key (Bazarr) in Jellyfin Dashboard → API Keys. In Bazarr Settings → Integrations → Jellyfin, set Server URL to http://jellyfin:8096, paste the key, Test and Save. Never use localhost inside the container.'
 ],[['Sonarr host / port','sonarr / 8989'],['Radarr host / port','radarr / 7878'],['Jellyfin URL','http://jellyfin:8096']]]
];
function codeValue(label,value){return E('label',{class:'copy-value'},label,E('input',{readonly:'',value,'aria-label':label,on:{focus:e=>e.target.select()}}))}
function connectionCard(s,g){
 const status=s.connected?'Connected':s.reachable?(s.configured?'Check key':'Running'):'Unavailable';
 const card=E('div',{class:'service-card'},E('div',{class:'service-head'},E('h3',{},s.name+' connection'),E('span',{class:'status '+(s.connected?'complete':'')},status)));
 const keyPath=s.id==='seerr'?'Settings → General → API Key':'Settings → General → Security → API Key (enable Show Advanced if hidden)';
 card.append(E('p',{},s.connected?'Key verified. No manual entry necessary.':'Use the automatic import command above, or find the existing API key at '+keyPath+'. Do not regenerate an existing key.'),E('p',{},E('a',{href:portUrl(s.port)+(s.id==='seerr'?'/settings/main':'/settings/general'),target:'_blank',rel:'noopener noreferrer'},'Open API key settings ↗')));
 const field=E('input',{type:'password',placeholder:s.configured?'Replace saved API key':'Paste API key',autocomplete:'off'}),message=E('p',{class:'error'}),form=E('form',{class:'downloadform'},E('label',{},'API key',field),E('button',{type:'submit',class:'primary'},'Test & connect'),message);
 form.onsubmit=async e=>{e.preventDefault();const b=$('button',form);b.disabled=true;try{if(!field.value.trim())throw Error('Enter a key.');await api('integration',{service:s.id,key:field.value.trim()});toast(s.name+' connected');if(g===generation)render()}catch(e){message.textContent=e.message;b.disabled=false}};
 card.append(form);if(s.configured)card.append(button('Disconnect',async()=>{if(confirm('Remove this key?')){try{await api('integration',{service:s.id,key:''});render()}catch(e){toast(e.message)}}}));
 return card
}
function libraryForm(kind,path,g){
 const message=E('p',{class:'error'});const b=button('Add library',async()=>{b.disabled=true;try{const r=await api('add-library',{type:kind,path});toast(r.existing?'Folder already added.':'Library added; Jellyfin is scanning.');if(g===generation)render()}catch(e){message.textContent=e.message;b.disabled=false}},'primary');
 return E('div',{class:'library-row'},codeValue(kind==='movies'?'Movies':kind==='tvshows'?'TV shows':'Videos',path),b,message)
}
function nasPanel(nas,g){
 const root=E('div',{class:'nas-panel'});
 if(!nas.enabled){const mode=E('select',{'aria-label':'NAS connection method'},E('option',{value:'smb'},'SMB · Windows or Linux'),E('option',{value:'bind'},'Already mounted folder'),E('option',{value:'nfs'},'NFSv4 · Linux / supported Docker'));const guide=E('div',{class:'nas-guide'});
 const options={
 smb:['compose.nas-smb.yaml','NAS_HOST=192.168.1.10\nNAS_SHARE=Media\nNAS_SMB_USER=homeflix_reader\nNAS_SMB_PASSWORD=your-private-password','Use a read-only SMB account. Docker must support CIFS. Docker volume metadata contains the credentials; keep .env private and consider a host mount instead.'],
 bind:['compose.nas.yaml','NAS_MEDIA_PATH=C:/Media','Mount the NAS on the host first. Use a Docker-accessible folder, e.g. C:/Media on Windows or /mnt/nas/media on Linux. Mapped drives may not be visible to Docker Desktop.'],
 nfs:['compose.nas-nfs.yaml','NAS_HOST=192.168.1.10\nNAS_EXPORT=/volume1/Media','Enable NFSv4 on the NAS and allow the Docker daemon to access the read-only export.']
 };
 const update=()=>{const [file,env,note]=options[mode.value];guide.replaceChildren(E('p',{},note),E('p',{},'Add these example settings, replacing them with your own values, to your private .env file:'),E('pre',{},env),E('p',{},'Run from the HomeFlix repository:'),E('pre',{},'docker compose -f compose.yaml -f '+file+' up -d --build'),E('p',{},'Keep using this overlay in future Compose commands. Return after containers restart.'))};
 mode.onchange=update;update();root.append(notice('NAS not attached','Choose a connection method.'),E('label',{},'Connection method',mode),guide);return root}
 if(!nas.accessible){root.append(notice('NAS cannot be read',nas.error||'Check the mount and permissions.'));return root}
 const dirs=nas.directories||[];root.append(E('div',{class:'notice'},E('strong',{},'NAS reachable in Jellyfin'),E('p',{},nas.path+' · '+dirs.length+' subfolder(s) shown, '+nas.fileCount+' file(s) at root.')));
 if(!dirs.length&&!nas.fileCount)root.append(notice('Folder appears empty','Confirm this is the correct mounted share before scanning.'));
 const folder=E('select',{},E('option',{value:nas.path},nas.path+' (entire share)'),dirs.map(x=>E('option',{value:x},x))),kind=E('select',{},E('option',{value:'movies'},'Movies'),E('option',{value:'tvshows'},'TV shows'),E('option',{value:'homevideos'},'Videos')),message=E('p',{class:'error'}),form=E('form',{class:'downloadform'},E('label',{},'Media folder',folder),E('label',{},'Library type',kind),E('button',{type:'submit',class:'primary'},'Add NAS library'),message);
 form.onsubmit=async e=>{e.preventDefault();const b=$('button',form);b.disabled=true;try{const r=await api('add-library',{type:kind.value,path:folder.value});toast(r.existing?'Folder already added.':'NAS library added. Jellyfin is scanning.');if(g===generation)render()}catch(e){message.textContent=e.message;b.disabled=false}};
 root.append(form,E('p',{},'For folders nested more deeply, add them in Jellyfin Dashboard → Libraries.'));return root
}
function autoLinkPanel(g){
 const status=E('div',{class:'stack-results'}),profileBox=E('div',{class:'setup-values'},E('p',{},'Loading quality profiles…'));
 const name=E('input',{autocomplete:'off',placeholder:'qBittorrent username'}),pw=E('input',{type:'password',autocomplete:'off',placeholder:'qBittorrent password'}),baz=E('input',{type:'password',autocomplete:'off',placeholder:'Optional Bazarr API key'});
 const profiles={},ack=E('input',{type:'checkbox',required:''}),submit=E('button',{type:'submit',class:'primary'},'Connect missing services'),form=E('form',{class:'downloadform'},E('div',{class:'setup-values'},E('label',{},'qBittorrent username',name),E('label',{},'qBittorrent password',pw)),profileBox,E('label',{},'Bazarr API key (optional)',baz),E('label',{class:'check'},ack,'I want HomeFlix to create missing service connections and configure the paths shown below. Existing conflicting connections or active downloads will be left unchanged.'),submit,status);
 submit.disabled=true;
 api('stack-options').then(v=>{if(g!==generation)return;profileBox.replaceChildren();for(const service of ['radarr','sonarr']){const pick=E('select',{},E('option',{value:''},'Choose a quality profile'),(v[service]||[]).map(x=>E('option',{value:x.id},x.name)));profiles[service]=pick;profileBox.append(E('label',{},(service==='radarr'?'Movie':'Series')+' quality profile',pick))}submit.disabled=false}).catch(e=>{profileBox.replaceChildren(E('p',{class:'error'},e.message));submit.disabled=false});
 form.onsubmit=async ev=>{ev.preventDefault();submit.disabled=true;status.replaceChildren(E('p',{},'Applying missing connections. This can take a few moments…'));const payload={username:name.value,password:pw.value,bazarrKey:baz.value,confirm:ack.checked};for(const service of ['sonarr','radarr'])if(profiles[service]?.value)payload[service+'Profile']=Number(profiles[service].value);
 try{const result=await api('stack-configure',payload);pw.value='';baz.value='';status.replaceChildren(...result.map(r=>E('div',{class:'stack-result'},E('strong',{},r.step),E('span',{class:'status '+(r.status==='ok'?'complete':r.status==='error'?'failed':'')},r.status==='ok'?'Ready':r.status==='review'?'Review':'Failed'),E('p',{},r.message))));toast('Connection setup finished. Review the results.')}catch(e){status.replaceChildren(E('p',{class:'error'},e.message))}finally{submit.disabled=false}};
 return E('section',{class:'auto-keys'},E('h2',{},'Connect your media stack'),E('p',{},'Finish account setup and API-key import first. Enter your qBittorrent credentials and choose quality profiles. The password is sent to the local download client and its new Sonarr/Radarr connections, not saved by HomeFlix.'),E('div',{class:'setup-values'},[['Temporary downloads','/data/downloads/incomplete'],['Movie downloads','/data/downloads/movies'],['TV downloads','/data/downloads/tv'],['Finished movies','/data/media/movies'],['Finished TV','/data/media/tv'],['Finished videos','/data/media/videos']].map(([k,v])=>codeValue(k,v))),form,E('p',{},'Bazarr: find its API key in Settings → General → Security. Only authorized media sources should be configured manually in Prowlarr.'));
}
function storagePanel(){
 return E('section',{class:'auto-keys'},E('h2',{},'Storage locations'),E('p',{},config.hostStorage?'Custom host storage overlay enabled.':'Default Docker volume storage is active.'),E('p',{},'To choose your own folders, create separate writable host directories and set these values in your private .env file. Example for Windows:'),E('pre',{},'HOMEFLIX_DOWNLOAD_PATH=D:/HomeFlixMedia/downloads\nHOMEFLIX_LIBRARY_PATH=D:/HomeFlixMedia/library'),E('p',{},'Linux example: /srv/homeflix/downloads and /srv/homeflix/library. Ensure the Docker user can write to them.'),E('pre',{},'docker compose -f compose.yaml -f compose.storage.yaml up -d --build'),E('p',{},'Existing data is not moved automatically. Back up and migrate before switching. If using NAS read-only playback too, include its overlay as an additional -f file. The applications keep the same /data paths.'));
}
async function setup(g){
 if(!user.admin){app.replaceChildren(notice('Administrator access required','Only administrators can configure services.'));return}
 const [v,progress,libs,nas]=await Promise.all([api('services'),api('onboarding'),api('libraries').catch(()=>[]),api('nas').catch(()=>({enabled:config.nasEnabled,accessible:false,error:'Jellyfin NAS check failed.'}))]);if(g!==generation)return;
 const keyServices=v.filter(s=>s.requiresKey);const connected=keyServices.filter(s=>s.connected).length;
 const autoKeys=E('section',{class:'auto-keys'},E('div',{class:'service-head'},E('div',{},E('h2',{},'Connect your API keys'),E('p',{},connected+' of '+keyServices.length+' service keys verified')),E('span',{class:'status '+(connected===keyServices.length?'complete':'')},connected===keyServices.length?'Connected':'Setup required')),E('p',{},'After completing each service’s first-run login, run this command in the HomeFlix repository terminal. It imports and tests Sonarr, Radarr, Prowlarr and Seerr keys without displaying them.'),codeValue('Windows PowerShell or Linux terminal','docker compose --profile tools run --rm --build --no-deps key-import'),E('div',{class:'key-summary'},keyServices.map(s=>E('span',{class:'status '+(s.connected?'complete':'')},s.name+': '+(s.connected?'Connected':s.configured?'Check key':'Not connected')))),button('Refresh connection checks',render,'primary'),E('p',{},'No API key is required for Jellyfin sign-in, qBittorrent or HomeFlix itself. Bazarr uses the Sonarr and Radarr keys; it does not require its own key for HomeFlix. If any key is missing, finish the relevant service setup and rerun the command or use its manual connection form.'));

 const selected=setupSteps.find(s=>s[0]===wizardStep)||setupSteps.find(s=>!progress.steps[s[0]])||setupSteps[0];const [id,name,role,instructions,values]=selected;wizardStep=id;
 const index=setupSteps.indexOf(selected),done=Object.values(progress.steps).filter(s=>s==='complete').length,skipped=Object.values(progress.steps).filter(s=>s==='skipped').length,service=v.find(x=>x.id===id);
 const setStep=async status=>{try{await api('onboarding',{step:id,status});wizardStep=setupSteps[index+1]?.[0]||null;if(g===generation)render()}catch(e){toast(e.message)}};
 const nav=E('div',{class:'wizard-nav'},setupSteps.map((s,i)=>E('button',{class:'wizard-tab '+(s[0]===id?'active':''),on:{click:()=>{wizardStep=s[0];render()}}},E('span',{class:'step-num'},progress.steps[s[0]]==='complete'?'✓':progress.steps[s[0]]==='skipped'?'–':i+1),E('span',{},s[1],E('small',{},progress.steps[s[0]]==='skipped'?'Skipped':s[2])))));
 const detail=E('section',{class:'wizard-detail'},E('p',{class:'kicker'},'STEP '+(index+1)+' OF '+setupSteps.length),E('h2',{},name+' setup'),E('p',{},role),service?E('div',{class:'toolbar'},E('a',{href:id==='jellyfin'?jfUrl():portUrl(service.port),target:'_blank',rel:'noopener noreferrer'},'Open '+name+' ↗'),E('span',{class:'status '+(service.reachable?'complete':'failed')},service.reachable?'Running':'Unavailable')):null,E('ol',{class:'setup-instructions'},instructions.map(t=>E('li',{},t))));
 if(values){const vals=[...values];if(['sonarr','radarr'].includes(id))vals.splice(2,0,['Download client port',String(v.find(s=>s.id==='qbittorrent')?.port||8081)]);detail.append(E('div',{class:'setup-values'},vals.map(([l,val])=>codeValue(l,val))))}
 if(id==='jellyfin')detail.append(E('h3',{},'Local libraries'),E('p',{},'Add default storage-backed libraries with one click each.'),E('div',{class:'local-libraries'},[['movies','/data/media/movies'],['tvshows','/data/media/tv'],['homevideos','/data/media/videos']].map(([kind,path])=>libs.some(x=>x.paths.includes(path))?E('div',{class:'library-row'},codeValue(kind,path),E('span',{class:'status complete'},'Added')):libraryForm(kind,path,g))));
 if(id==='nas')detail.append(nasPanel(nas,g),E('p',{},'Existing NAS libraries: '+(libs.filter(l=>l.paths.some(p=>p.startsWith('/nas/media'))).map(l=>l.name).join(', ')||'None')));
 if(service?.requiresKey)detail.append(connectionCard(service,g));
 const back=button('Previous',()=>{wizardStep=setupSteps[Math.max(0,index-1)][0];render()});back.disabled=index===0;
 detail.append(E('div',{class:'wizard-actions'},back,button(['nas','bazarr'].includes(id)?'Skip optional step':'Do this later',()=>setStep('skipped')),button('Mark complete & continue',()=>setStep('complete'),'primary')));
 app.replaceChildren(E('h1',{},'Set up HomeFlix'),E('p',{},'Create local accounts, connect services and add your media. Progress is remembered on this server.'),autoKeys,autoLinkPanel(g),storagePanel(),E('div',{class:'progress-summary'},E('strong',{},done+' of '+setupSteps.length+' completed'),E('span',{},skipped+' skipped'),E('progress',{value:done,max:setupSteps.length})),E('div',{class:'wizard-layout'},nav,detail),E('div',{class:'toolbar'},button('Refresh checks',render),button('Go to library',()=>setView('home'),'primary')),E('p',{},'Completion confirms your manual setup. Connected API keys prove connectivity, not that every provider or setting is correct.'));
}
async function requestDetail(x){
 const message=E('p',{class:'error'}),seasons=E('div',{class:'seasonchoices'}),checks=[],ack=E('input',{type:'checkbox',required:''}),submit=E('button',{class:'primary',type:'submit'},'Submit request'),form=E('form',{class:'downloadform'},seasons,E('label',{class:'check'},ack,'I confirm this title will be acquired only from authorized sources.'),submit,message);
 const container=E('div',{},E('div',{class:'detailhead'},x.image?image(x.image,x.title):E('div',{class:'poster'},E('span',{},x.title[0])),E('div',{},E('p',{class:'kicker'},x.mediaType==='movie'?'FILM':'SERIES'),E('h1',{},x.title),E('p',{},x.year||''),E('p',{},x.overview||''))),form);
 show(container);
 if(x.mediaType==='tv'){submit.disabled=true;seasons.append(E('p',{},'Loading seasons…'));try{const v=await api('seasons?id='+x.id);seasons.replaceChildren(E('h3',{},'Select seasons'));for(const n of v){const input=E('input',{type:'checkbox'});if(n.number>0)input.checked=true;checks.push([input,n.number]);seasons.append(E('label',{class:'check'},input,n.name+' · '+n.episodes+' episodes'))}submit.disabled=!checks.length;if(!checks.length)message.textContent='No seasons found.'}catch(e){message.textContent=e.message}}
 form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;try{await api('request',{id:x.id,mediaType:x.mediaType,seasons:checks.filter(([input])=>input.checked).map(([,n])=>n),authorized:ack.checked});dlg.close();toast('Request submitted to Seerr.')}catch(e){message.textContent=e.message}finally{submit.disabled=false}};
}
function show(node){if(!player)dlg.classList.remove('watch-dialog');content.replaceChildren(node);if(!dlg.open)dlg.showModal()}
function sourceDetail(x){const title=E('input',{value:x.title||'',required:''}),category=E('select',{},E('option',{value:'videos'},'Videos'),E('option',{value:'movies'},'Films'),E('option',{value:'tv'},'Series episode')),season=E('input',{type:'number',min:'0',max:'99',value:'1'}),episode=E('input',{type:'number',min:'1',max:'999',value:'1'}),epFields=E('div',{class:'inline',hidden:''},E('label',{},'Season',season),E('label',{},'Episode',episode)),check=E('input',{type:'checkbox',required:''}),msg=E('p',{class:'error'}),form=E('form',{class:'downloadform'},E('label',{},'Library title',title),E('label',{},'Destination',category),epFields,E('label',{class:'check'},check,'I have permission from the rights holder and the provider to download and store this video.'),E('button',{class:'primary',type:'submit'},'Add to download queue'),msg);category.onchange=()=>epFields.hidden=category.value!=='tv';form.onsubmit=async e=>{e.preventDefault();const b=$('button',form);b.disabled=true;try{await api('jobs',{source:x.source,id:x.id,title:title.value,category:category.value,season:Number(season.value),episode:Number(episode.value),authorized:check.checked});dlg.close();toast('Added to download queue.');setView('jobs')}catch(e){msg.textContent=e.message}finally{b.disabled=false}};show(E('div',{},E('p',{class:'kicker'},x.source==='archive'?'INTERNET ARCHIVE':'YOUTUBE'),E('h2',{},x.title||'Import a video'),E('p',{},E('a',{href:x.url,target:'_blank',rel:'noopener noreferrer'},'Open source and verify rights ↗')),x.license?E('p',{},'Listed license: '+x.license):null,user.admin&&(x.source!=='youtube'||config.youtubeDownload)?form:notice('Import unavailable',x.source==='youtube'&&!config.youtubeDownload?'YouTube downloads are disabled by default.':'Ask your library administrator to import this title.')))}
async function detail(id){try{const i=await api('item/'+id);const info=E('div',{},E('p',{class:'kicker'},i.Type||'VIDEO'),E('h1',{},i.Name),E('p',{},[i.ProductionYear,i.OfficialRating,i.RunTimeTicks?Math.round(i.RunTimeTicks/600000000)+' min':null].filter(Boolean).join('  ·  ')),E('p',{},i.Overview||'No description available.'),E('div',{class:'hero-actions'},i.Type!=='Series'?button('▶ Play',()=>play(i),'primary'):null,button('Open in Jellyfin',()=>window.open(jfUrl(id),'_blank','noopener'))));const wrap=E('div',{},E('div',{class:'detailhead'},image('/api/image/'+id,i.Name),info));show(wrap);if(i.Type==='Series'){const eps=await api('episodes/'+id);if(!dlg.open)return;wrap.append(E('h2',{},'Episodes'),E('div',{class:'episodes'},(eps.Items||[]).map(e=>button('S'+(e.ParentIndexNumber||0)+' E'+(e.IndexNumber||0)+' · '+e.Name,()=>play(e),'episode'))));if(!eps.Items?.length)wrap.append(notice('No episodes yet','Import episodes into this series.'))}}catch(e){toast(e.message)}}
function sendProgress(action){if(!player||!playingItem||!playerReady)return;api('progress/'+playingItem.Id,{action,seconds:player.currentTime||0,paused:player.paused}).catch(()=>{})}
function stopPlayer(){if(player){sendProgress('Stopped');playerReady=false;player.pause();player.removeAttribute('src');player.load();player=null;playingItem=null}}
function play(i){
 stopPlayer();playingItem=i;lastProgress=0;
 const video=E('video',{controls:'',autoplay:'',playsinline:'',src:'/api/video/'+i.Id,'aria-label':titleOf(i)});player=video;
 const status=E('p',{class:'player-status',role:'status'},'Direct playback');
 let ready=false;
 video.addEventListener('loadedmetadata',()=>{if(player!==video)return;const ticks=i.UserData?.PlaybackPositionTicks;if(ticks&&ticks/1e7<video.duration)video.currentTime=ticks/1e7;ready=true;playerReady=true;sendProgress('Playing')});
 video.addEventListener('timeupdate',()=>{if(player===video&&ready&&Date.now()-lastProgress>15000){lastProgress=Date.now();sendProgress('Progress')}});
 video.addEventListener('pause',()=>{if(player===video&&ready)sendProgress('Progress')});
 video.addEventListener('ended',()=>{if(player===video&&ready)sendProgress('Progress')});
 video.addEventListener('error',()=>{if(player===video)status.textContent='This video may require transcoding. Use the Jellyfin playback option below.'});
 const seek=offset=>{if(Number.isFinite(video.duration))video.currentTime=Math.max(0,Math.min(video.duration,video.currentTime+offset))};
 const fullscreen=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else if(video.requestFullscreen)await video.requestFullscreen();else if(video.webkitEnterFullscreen)video.webkitEnterFullscreen();else status.textContent='Use the full-screen control in your video player.'}catch{status.textContent='Full screen is unavailable on this device.'}};
 dlg.classList.add('watch-dialog');
 show(E('div',{class:'watch-screen'},E('div',{class:'watch-title'},E('p',{class:'kicker'},'HOMEFLIX PLAYER'),E('h2',{},titleOf(i)),i.SeriesName?E('p',{},i.Name):null),video,E('div',{class:'watch-tools'},button('↶ 10 sec',()=>seek(-10)),button('10 sec ↷',()=>seek(10)),button('Full screen',fullscreen),button('Play in Jellyfin ↗',()=>window.open(jfUrl(i.Id),'_blank','noopener'))),status));
}
$('#close').onclick=()=>dlg.close();dlg.addEventListener('close',()=>{const hadPlayer=!!player;stopPlayer();dlg.classList.remove('watch-dialog');if(hadPlayer&&user&&current==='home')render()});document.querySelectorAll('header button[data-view]').forEach(b=>b.onclick=()=>setView(b.dataset.view));$('#logout').onclick=async()=>{try{await api('logout',{})}finally{stopPlayer();loginScreen()}};window.addEventListener('hashchange',()=>{if(user&&location.hash.slice(1)!==current&&['home','movies','tv','videos','discover','jobs','setup'].includes(location.hash.slice(1)))setView(location.hash.slice(1))});(async()=>{try{config=await api('config');await start()}catch{loginScreen()}})();
