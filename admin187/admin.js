'use strict';
const $ = id => document.getElementById(id);
const statusLine = $('status');
const view = $('view');
const retryAdmin = $('retryAdmin2781');
let opening = false;
const sections = ['Dashboard', 'Manage items', 'Deleted items', 'Add new item', 'Manage categories', 'Currency pricing', 'Discounts',
    'Scheduled releases', 'Limited editions', 'Sales statistics', 'VIP Management', 'Gold Purchase Management', 'Player accounts', 'HOTEM accounts', 'Beta Testers', 'Game diagnostics', 'Activity history', 'Security settings'];
const game = 'https://spring-queen-3987.kgilaitis.workers.dev/';
let objectUrl;
function discardPreview() {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = undefined;
}
const shortcuts260 = new Map([
    ['marketplace','Manage items'],['vip','VIP Management'],['gold','Gold Purchase Management'],['players','Player accounts'],['beta-testers','Beta Testers'],['sales','Sales statistics'],
    ['security','Security settings'],['diagnostics','Game diagnostics'],['activity','Activity history'],['dashboard','Dashboard']
]);
const pendingSection260 = 'hotemAdminNavigation260';
function storedSection260() {
    try { return sessionStorage.getItem(pendingSection260); } catch { return null; }
}
const requestedSection260 = shortcuts260.get(location.hash.slice(1)) || storedSection260();
let context, selected = sections.includes(requestedSection260) ? requestedSection260 : sections[0], generation = 0;
let marketCategory281='', marketHero281='';
const marketSections281=new Set(['Manage items','Deleted items','Currency pricing','Discounts','Scheduled releases','Limited editions']);
const fallbackHeroes281=['Phoenix','Glacius','Volt','Anubis','Sylvara','Nova','Phantom','Chronos','Titan','Seraphina'];
const heroes281=()=>Array.isArray(context?.heroes)?context.heroes:fallbackHeroes281.map((name,id)=>({name,id}));
const defaultSkin281=item=>item?.default_skin===true||item?.id===''||
    (['inferno_phoenix','dark_anubis','eternal_skin'].includes(item?.id)&&!item.media&&!item.animation);
const heroCategory281=category=>context?.category_details?.some(c=>c.name===category&&c.slot==='skin');
try {
    marketCategory281=sessionStorage.getItem('hotemAdminMarketCategory281')||'';
    marketHero281=sessionStorage.getItem('hotemAdminMarketHero281')||'';
} catch {}
function rememberMarket281(){
    try{
        sessionStorage.setItem('hotemAdminMarketCategory281',marketCategory281);
        sessionStorage.setItem('hotemAdminMarketHero281',marketHero281);
    }catch{}
}

function node(parent, tag, text) {
    const element = document.createElement(tag);
    element.textContent = text ?? '';
    parent.append(element);
    return element;
}

function action(parent, name, fn) {
    const button = node(parent, 'button', name);
    button.type = 'button';
    button.onclick = async () => {
        button.disabled = true;
        statusLine.textContent = '';
        try { await fn(); } catch (error) { statusLine.textContent = error.message; }
        finally { button.disabled = false; }
    };
    return button;
}

// This popup is the only transient UI holding the freshly generated credentials.
let reviewerMutation294=false;
async function reviewerRequest294(fn){
    if(reviewerMutation294){await RoyalDialog293.alert("A reviewer password request is already in progress.",{title:"Please wait"});return;}
    reviewerMutation294=true;
    try{await fn();}catch(e){if(context)await RoyalDialog293.alert(e.message,{title:"Reviewer password request"});throw e;}
    finally{reviewerMutation294=false;}
}
function reviewerPasswordPanel294(result){
    return new Promise(resolve=>{
        const last=document.activeElement;
        const d=document.createElement('dialog');d.id='reviewerPassword294';
        d.setAttribute('aria-labelledby','reviewerTitle294');d.setAttribute('aria-describedby','reviewerWarning294');
        const heading=node(d,'h2','Reviewer password ready');heading.id='reviewerTitle294';
        const warning=node(d,'p','Save these details now. This password is displayed only once.');warning.id='reviewerWarning294';
        node(d,'p','Player #'+result.player_id+' · Non-admin reviewer');
        const user=node(d,'label','Username');const name=node(user,'input');name.value=result.username;name.readOnly=true;
        const label=node(d,'label','New password');const pw=node(label,'input');pw.value=result.password;pw.readOnly=true;pw.autocomplete='off';pw.spellcheck=false;
        const info=node(d,'p','');info.setAttribute('role','status');info.setAttribute('aria-live','polite');
        const actions=node(d,'div');actions.className='reviewerActions294';
        // If clipboard permission fails, expose a selectable text field rather
        // than claiming it was copied. Clear all fields when the dialog closes.
        const manual=node(d,'textarea');manual.hidden=true;manual.readOnly=true;manual.setAttribute('aria-label','Select and copy sign-in details');
        async function copy(value,field){
            try{await navigator.clipboard.writeText(value);info.textContent='Copied to clipboard.';return;}catch{}
            if(!field){manual.hidden=false;manual.value=value;field=manual;}
            field.focus();field.select();try{if(document.execCommand('copy')){info.textContent='Copied to clipboard.';return;}}catch{}
            info.textContent='Clipboard access unavailable. Select and copy the highlighted text manually.';
        }
        const copyPw=node(actions,'button','Copy password');copyPw.type='button';copyPw.onclick=()=>copy(pw.value,pw);
        const copyAll=node(actions,'button','Copy sign-in details');copyAll.type='button';copyAll.onclick=()=>copy('Username: '+name.value+'\nPassword: '+pw.value);
        const done=node(actions,'button','Done — clear password');done.type='button';done.className='reviewerDone294';done.onclick=()=>d.close();
        let settled=false;
        const finish=()=>{if(settled)return;settled=true;name.value=pw.value=manual.value='';result.password='';d.remove();if(last?.isConnected)last.focus({preventScroll:true});resolve();};
        d.addEventListener('cancel',event=>{event.preventDefault();info.textContent='Copy or securely save the password, then choose Done.';});
        d.addEventListener('close',finish);
        document.body.append(d);
        try{d.showModal();copyPw.focus();}catch{d.setAttribute('open','');d.scrollIntoView();copyPw.focus();done.onclick=finish;}
    });
}

function signedOut() {
    document.getElementById("reviewerPassword294")?.close();
    discardPreview();
    context = null;
    generation++;
    $('login').hidden = false;
    $('workspace').hidden = true;
    view.replaceChildren();
    statusLine.textContent = '';
    retryAdmin.hidden = true;
}

async function api(path, body, type = 'application/json', allowAnonymous = false) {
    const options = {cache: 'no-store'};
    if (body !== undefined) {
        options.method = 'POST';
        options.headers = {'Content-Type': type};
        options.body = type === 'application/json' ? JSON.stringify(body) : body;
    }
    // Read-only calls may wait for a sleeping server. Never automatically
    // retry a mutation (including payments, uploads or item changes).
    const controller = new AbortController();
    const reviewerMutation=path==='hotem291/reviewer'||(path==='hotem291/manage'&&body?.action==='rotate_reviewer');
    if (body === undefined||reviewerMutation) options.signal = controller.signal;
    const timeout = body === undefined||reviewerMutation ? setTimeout(() => controller.abort(), reviewerMutation?60000:90000) : null;
    let response, data;
    try {
        response = await fetch('/admin/api/' + path, options);
        try { data = await response.json(); } catch { data = null; }
    } catch (error) {
        throw Error(reviewerMutation ? 'The password request could not be confirmed. The password may already have changed. If needed, generate a new password once the server is available.' : error.name === 'AbortError'
            ? 'Server is taking too long. Retry when it is ready.'
            : 'Connection unavailable. Check your connection and retry.');
    } finally { clearTimeout(timeout); }
    if (!response.ok) {
        if (response.status === 401 && !allowAnonymous) signedOut();
        const error = Error(typeof data?.detail === 'string' ? data.detail
            : 'Server request failed (HTTP ' + response.status + ').');
        error.status = response.status;
        throw error;
    }
    if (data === null) throw Error('Server returned an unexpected response. Please retry.');
    return data;
}

function media(parent, source, audio) {
    if (!source) return;
    const element = node(parent, audio ? 'audio' : 'img');
    if (audio) {
        element.controls = true;
        element.preload = 'none';
    } else {
        element.alt = 'Item preview';
        element.loading = 'lazy';
    }
    element.src = source;
}

function card(parent, item) {
    const box = node(parent, 'article');
    node(box, 'h3', item.name);
    if(item.artwork)media(box,'/market187/media/'+item.artwork,false);
    if (item.media) media(box, '/market187/media/' + item.media, item.slot === 'music');
    else if (item.asset) media(box, game + 'assets/' + item.asset, false);
    node(box, 'p', item.description);
    const heroName=item.slot==='skin'?heroes281().find(h=>h.id===item.hero)?.name:null;
    node(box, 'p', item.category + (heroName?' · '+heroName:'') + ' · ' + item.rarity);
    const price = (old, current, label) => old === current ? current + ' ' + label : old + ' → ' + current + ' ' + label;
    node(box, 'p', item.free?'Free':price(item.gold,item.gold_now,'Gold')+(item.gems_now!=null?' · '+price(item.gems,item.gems_now,'Gems'):''));
    return box;
}

function local(date) {
    if (!date) return '';
    const value = new Date(date);
    return new Date(value.getTime() - value.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

async function lifecycle(item, retired) {
    if(defaultSkin281(item))throw Error('Default hero skins are protected.');
    if (!await RoyalDialog293.confirm(retired ? `Delete ${item.name} from the marketplace? Existing owners keep access.` : `Restore ${item.name} as unpublished?`)) return;
    await api('item-lifecycle', {id: item.id, revision: item.revision, retired});
    await show(retired ? 'Deleted items' : 'Manage items');
    statusLine.textContent = retired ? 'Item deleted from sale. Owners retain access.' : 'Item restored. Publish it when ready.';
}

function editor(item = {}) {
    if(item.id!==undefined&&defaultSkin281(item))throw Error('Default hero skins are protected.');
    const returnSection=marketSections281.has(selected)?selected:'Manage items';
    discardPreview();
    generation++;
    view.replaceChildren();
    action(view,'‹ Back to items',()=>show(returnSection));
    node(view, 'h2', item.id ? 'Edit ' + item.name : 'Add new item');
    const form = node(view, 'form');
    const fields = node(form, 'div');
    fields.className = 'fields';
    const field = (label, tag, type, value) => {
        const wrapper = node(fields, 'label', label);
        const input = node(wrapper, tag);
        if (type) input.type = type;
        if (tag !== 'select') input.value = value ?? '';
        return input;
    };
    const select = (label, values, value) => {
        const input = field(label, 'select');
        for (const option of values) node(input, 'option', option).value = option;
        if (value) input.value = value;
        return input;
    };
    const number = (label, value, min = 1, max = 10000000) => {
        const input = field(label, 'input', 'number', value);
        input.min = min;
        input.max = max;
        return input;
    };
    const check = (label, value) => {
        const input = field(label, 'input', 'checkbox');
        input.checked = Boolean(value);
        return input;
    };
    const date = (label, key) => field(label, 'input', 'datetime-local', local(item[key]));
    const name = field('Item name', 'input', 'text', item.name);
    name.required = true;
    name.maxLength = 100;
    const description = field('Description', 'textarea', '', item.description);
    description.maxLength = 2000;
    const category = select('Category', context.categories, context.categories.includes(item.category)?item.category:context.categories.includes(marketCategory281)?marketCategory281:context.categories[0]);
    action(form,'Manage categories',()=>show('Manage categories'));
    const hero = field('Hero','select');
    hero.add(new Option('None',''));heroes281().forEach(h=>hero.add(new Option(h.name,String(h.id))));
    hero.value=item.hero!=null?String(item.hero):!item.id&&heroCategory281(category.value)?marketHero281:'';
    const syncHero281=()=>{
        const skin=heroCategory281(category.value);
        hero.parentElement.hidden=!skin;
        hero.required=skin&&!item.id;
        // Existing hero associations must be preserved by the server.
        hero.disabled=!!item.id&&item.hero!=null;
        if(!skin&&!item.id)hero.value='';
    };
    category.addEventListener('change',syncHero281);syncHero281();
    const animation = field('Animation media ID (optional)','input','text',item.animation||'');
    const animationUpload=field('Upload animation (GIF, WebP or PNG)','input','file');
    animationUpload.accept='image/gif,image/webp,image/png';
    const free = check('Free item',item.free);
    const rarity = select('Rarity', ['Common', 'Rare', 'Epic', 'Legendary'], item.rarity);
    const gold = number('Gold price', item.gold);
    gold.required = true; gold.disabled=free.checked; free.onchange=()=>{gold.disabled=free.checked;};
    const gemsAllowed = check('Allow Gem purchases', item.gems);
    const gems = number('Gem price', item.gems);
    gems.disabled = !gemsAllowed.checked;
    gems.required = true;
    gemsAllowed.onchange = () => { gems.disabled = !gemsAllowed.checked; };
    const published = check('Published', item.published);
    const featured = check('Featured', item.featured);
    const release = date('Release time (local)', 'release');
    const expires = date('Expiration time (local)', 'expires');
    const discount = number('Discount (%)', item.discount || 0, 0, 99);
    const start = date('Discount start (local)', 'discount_start');
    const end = date('Discount end (local)', 'discount_end');
    const upload = field('Media, up to 8 MiB (PNG, JPEG, WebP, GIF, MP3)', 'input', 'file');
    upload.accept = 'image/png,image/jpeg,image/webp,image/gif,audio/mpeg,.mp3';
    const artwork=field('Item display picture (PNG, JPEG, WebP · up to 5 MiB)','input','file');
    artwork.accept='image/png,image/jpeg,image/webp';
    const removeArtwork=check('Remove display picture',false);removeArtwork.disabled=!item.artwork;
    const remove = check('Remove uploaded media', false);
    remove.disabled = !item.media;
    const preview = node(form, 'section');
    const instant = input => input.value ? new Date(input.value).toISOString() : null;
    const details = () => ({name: name.value, description: description.value, category: category.value,
        category_slot: context.category_details.find(c=>c.name===category.value)?.slot||null,
        artwork:removeArtwork.checked?null:item.artwork||null,
        hero: hero.value===''?null:Number(hero.value), animation:animation.value.trim()||null, free:free.checked,
        rarity: rarity.value, media: remove.checked ? null : item.media || null, gold: free.checked?1:Number(gold.value),
        gems: gemsAllowed.checked ? Number(gems.value) : null, published: published.checked, featured: featured.checked,
        release: instant(release), expires: instant(expires), discount: Number(discount.value),
        discount_start: instant(start), discount_end: instant(end)});
    const buttons = node(form, 'div');
    buttons.className = 'actions';
    action(buttons, 'Preview', () => {
        discardPreview();
        preview.replaceChildren();
        const data = details();
        const now = new Date().toISOString();
        const factor = data.discount && data.discount_start <= now && now < data.discount_end ? (100 - data.discount) / 100 : 1;
        const box = card(preview, {...data, slot: data.category_slot||'',
            asset: item.asset, gold_now: Math.ceil(data.gold * factor), gems_now: Math.ceil(data.gems * factor)});
        const selectedPicture=artwork.files[0]||upload.files[0];
        if(selectedPicture){objectUrl=URL.createObjectURL(selectedPicture);media(box,objectUrl,!artwork.files[0]&&/\.mp3$/i.test(selectedPicture.name));}
    });
    const save = node(buttons, 'button', 'Save item');
    save.type = 'submit';
    if (item.id) action(buttons, 'Delete item', () => lifecycle(item, true)).className = 'danger';
    form.onsubmit = async event => {
        event.preventDefault();
        save.disabled = true;
        statusLine.textContent = '';
        try {
            const data = details(), file = upload.files[0];
            if (file) {
                if (file.size > 8 * 1024 * 1024) throw Error('Media exceeds 8 MiB.');
                data.media = (await api('upload', file, file.type || (/\.mp3$/i.test(file.name) ? 'audio/mpeg' : 'application/octet-stream'))).id;
            }
            const displayFile=artwork.files[0];
            if(displayFile){if(displayFile.size>5*1024*1024)throw Error('Display picture exceeds 5 MiB.');data.artwork=(await api('upload?purpose=artwork',displayFile,displayFile.type)).id;}
            const animatedFile=animationUpload.files[0];
            if(animatedFile){
                if(animatedFile.size>8*1024*1024)throw Error('Animation exceeds 8 MiB.');
                data.animation=(await api('upload',animatedFile,animatedFile.type)).id;
            }
            await api('items', {id: item.id, revision: item.revision || 0, item: data});
            discardPreview();
            await show(returnSection);
            statusLine.textContent = 'Item saved.';
        } catch (error) { statusLine.textContent = error.message; }
        finally { save.disabled = false; }
    };
}

function categoryManager(data){
 const slots=['skin','profile_background','picture','frame','menu','environment','music','arrow','trail','recovery','victory','seasonal'];
 function edit(current){
  const box=node(view,'article');node(box,'h3',current?.name||'New category');
  const form=node(box,'form');
  function field(label,tag,value,type){const line=node(form,'label',label+' ');const el=node(line,tag);if(type)el.type=type;if(tag==='select')slots.forEach(v=>el.add(new Option(v,v)));el.value=value??'';return el;}
  const name=field('Category name','input',current?.name,'text');name.required=true;name.maxLength=64;
  const slot=field('Equipment slot','select',current?.slot||'environment');slot.disabled=!!current;
  const icon=field('Icon','input',current?.icon||'◆','text');icon.maxLength=12;
  const description=field('Description','textarea',current?.description||'');description.maxLength=300;
  const order=field('Display order','input',current?.order??100,'number');order.min=0;order.max=10000;order.required=true;
  const enabled=field('Visible in shop','input','','checkbox');enabled.checked=current?.enabled??true;
  const save=node(form,'button','Save category');save.type='submit';
  form.onsubmit=async e=>{e.preventDefault();save.disabled=true;try{
   await api('categories259',{previous:current?.name||null,name:name.value.trim(),slot:slot.value,icon:icon.value,description:description.value,order:Number(order.value),enabled:enabled.checked});
   await show('Manage categories');statusLine.textContent='Category saved.';
  }catch(e){statusLine.textContent=e.message;save.disabled=false;}};
 }
 edit(null);data.category_details.forEach(c=>edit(c));
}
async function show(section, cursor, playerFilter = '') {
    discardPreview();
    const request = ++generation;
    selected = section;
    const hash = [...shortcuts260].find(([, value]) => value === section)?.[0];
    history.replaceState(null, '', location.pathname + location.search + (hash ? '#' + hash : ''));
    for (const button of $('navigation').children) {
        if (button.textContent === section) button.setAttribute('aria-current', 'page');
        else button.removeAttribute('aria-current');
    }
    view.replaceChildren();
    node(view, 'h2', section);
    if (section === 'Add new item') {
        const data = await api('items');
        if (request !== generation) return;
        context = data;
        return editor();
    }
    if(section==='Beta Testers')return betaTesters298(request);
    if(section==='HOTEM accounts'){
        const form=node(view,'div');form.className='reviewerForm294';node(form,'p','Invite a player by email, or create a dedicated non-admin reviewer. New reviewer passwords appear only once.');
        const u=node(form,'input');u.placeholder='Username';u.maxLength=24;u.setAttribute('aria-label','Username');
        const e=node(form,'input');e.placeholder='Email address';e.type='email';e.setAttribute('aria-label','Email address');
        const controls=node(form,'div');controls.className='reviewerActions294';
        action(controls,'Send player invitation',async()=>{await api('hotem291/invite',{username:u.value,email:e.value,short_code:true});statusLine.textContent='Invitation sent.';});
        action(controls,'Create Play reviewer',()=>reviewerRequest294(async()=>{
            const result=await api('hotem291/reviewer',{username:u.value});
            if(context)await reviewerPasswordPanel294(result);
        }));
        action(controls,'Refresh accounts',()=>show(section));
        const accounts=await api('hotem291');if(request!==generation)return;
        const list=node(view,'div');list.className='reviewerList294';
        for(const row of accounts){const box=node(list,'article');node(box,'h3',row.username+' · Player #'+row.player_id);node(box,'p',(row.reviewer?'Play reviewer':row.email)+' · '+(row.disabled?'Disabled':'Active'));
        const actions=node(box,'div');actions.className='reviewerActions294';
        const manage=async act=>{
            if(act==='rotate_reviewer'){
                const yes=await RoyalDialog293.confirm('Generate a new password for '+row.username+'? The old password will stop working and existing password sessions will end. Player ID and progress will remain saved.',{title:'Generate new reviewer password',accept:'Generate password'});
                if(!yes||!context)return;
                statusLine.textContent='Generating new password…';
            }
            const result=await api('hotem291/manage',{player_id:row.player_id,action:act});
            if(result.password){statusLine.textContent='';if(context)await reviewerPasswordPanel294({...result,username:row.username,player_id:row.player_id});}
            else await show(section);
        };
        action(actions,row.disabled?'Enable password login':'Disable password login',()=>manage(row.disabled?'enable':'disable'));
        action(actions,'Revoke password sessions',()=>manage('revoke'));if(row.reviewer)action(actions,'Generate new password',()=>reviewerRequest294(()=>manage('rotate_reviewer')));}
        return;
    }
    if (section === 'VIP Management') return vipManager269(request);
    if (section === 'Gold Purchase Management') return goldManager270(request);
    if (section === 'Security settings') {
        node(view, 'p', 'Signed in as Player #' + context.player + '. Sessions expire after 15 minutes of inactivity or 8 hours total.');
        node(view, 'p', 'Administrator access is controlled by Google account identities in the server configuration. Player #6 has the in-game owner shortcut only when its linked Google identity is allowlisted.');
        action(view, 'Sign out', async () => { await api('logout', {}); signedOut(); });
        if(String(context.player)==='6') await securityManager272(request);
        return;
    }
    if (section === 'Game diagnostics') {
        const data = await api('diagnostics260');
        if (request !== generation) return;
        const grid = node(view, 'div'); grid.className = 'cards';
        for (const [label,value] of [
            ['Database',data.database === 'connected' ? 'Connected' : 'Unavailable'],
            ['Registered accounts',data.accounts],['Google-linked accounts',data.linked_accounts],
            ['Recorded Solo matches · last 24h',data.recorded_matches_24h?.Solo ?? 0],
            ['Recorded Team matches · last 24h',data.recorded_matches_24h?.Team ?? 0],
            ['Marketplace catalogue entries',data.marketplace_items],['Admin events · last 24h',data.admin_events_24h]
        ]) { const box=node(grid,'article');node(box,'h3',label);node(box,'p',String(value)); }
        node(view,'p','Checked: '+new Date(data.checked_at).toLocaleString());
        node(view,'p','Recorded match counts are based on saved results. Device frame timing and tap recordings remain local to the game.');
        action(view,'Refresh diagnostics',()=>show('Game diagnostics'));
        return;
    }
    if (section === 'Player accounts' || section === 'Activity history') {
        const history = section === 'Activity history';
        if (!history) {
            const form = node(view, 'form'); form.className = 'playerSearch260';
            const label = node(form, 'label', 'Find player by ID, username or email');
            const input = node(label, 'input'); input.type='search';input.maxLength=254;
            input.placeholder='Player ID, username or email';input.value=playerFilter;
            const submit=node(form,'button','Search');submit.type='submit';
            form.onsubmit=e=>{e.preventDefault(); const id=input.value.trim(); show(section,0,id).catch(error=>{statusLine.textContent=error.message;});};
            action(form,'Show all players',()=>show(section));
        }
        const query = new URLSearchParams({after:String(cursor||0)});
        if(playerFilter)query.set('q',playerFilter);
        const rows = await api(history ? 'activity' + (cursor ? '?before=' + cursor : '') : 'players?' + query.toString());
        if (request !== generation) return;
        for (const [id, a, b, c, d, e, f, reviewer, disabled] of rows) {
            const box = node(view, 'article');
            if (history) {
                node(box, 'h3', b + (c ? ' · ' + c : ''));
                node(box, 'p', 'Player #' + a + ' · ' + new Date(f).toLocaleString());
                if (e) {
                    if('gold' in e)node(box, 'p', 'Gold ' + (d?.gold ?? '—') + ' → ' + e.gold + ' · Gems ' + (d?.gems ?? '—') + ' → ' + (e.gems ?? '—'));
                    const changes = node(box, 'details');
                    node(changes, 'summary', 'Item settings before and after');
                    node(changes, 'pre', JSON.stringify({previous: d, current: e}, null, 2));
                }
            } else {
                node(box, 'h3', (e || a || 'Player') + ' · Player #' + id);
                const accountType = reviewer ? 'Google Play reviewer' : [b ? 'Google linked' : '', e ? 'HOTEM account' : ''].filter(Boolean).join(' + ') || 'Guest';
                node(box, 'p', accountType + (disabled ? ' · Password login disabled' : '') + ' · ' + c + ' Gold · ' + d + ' Gems');
                if(f)node(box,'p',f);
                if(a&&e&&a!==e)node(box,'p','Profile: '+a);
            }
        }
        if (!rows.length) node(view, 'p', 'No entries.');
        if (rows.length === 100) action(view, 'Next page', () => show(section, rows.at(-1)[0], playerFilter));
        if (cursor) action(view, 'First page', () => show(section,0,playerFilter));
        return;
    }
    if (section === 'Sales statistics' || section === 'Dashboard') {
        if (section === 'Dashboard') {
            const data = await api('items');
            if (request !== generation) return;
            const marketItems=data.items.filter(item=>!defaultSkin281(item));
            node(view, 'p', marketItems.filter(item => item.available).length + ' of ' + marketItems.length + ' items on sale');
        }
        const period = section === 'Dashboard' ? 'day' : cursor || 'day';
        const stats = await api('stats?period=' + period);
        if (request !== generation) return;
        const buttons = node(view, 'div');
        buttons.className = 'actions';
        for (const [label, value] of [['Today', 'day'], ['This week', 'week'], ['This month', 'month'], ['All time', 'all']]) {
            action(buttons, label, () => show('Sales statistics', value)).disabled = section !== 'Dashboard' && period === value;
        }
        node(view, 'p', stats.purchases + ' purchases · ' + stats.gold + ' Gold · ' + stats.gems + ' Gems');
        node(view, 'p', 'Verified live sales: £' + (stats.revenue_pence / 100).toFixed(2) + ' gross · UTC periods');
        if(stats.vip_live){const v=stats.vip_live;node(view,'h3','VIP live — all time');node(view,'p',v.active+' active memberships · '+v.paid+' paid invoices · £'+(v.pence/100).toFixed(2)+' gross invoiced (before refunds, fees and tax)');node(view,'p',v.founding+' Founding reservations or paid places · '+v.pending+' pending checkout(s). Checkout: '+v.checkout_mode+'.');}
        for (const [, name, count, gold, gems] of stats.items) node(view, 'p', name + ' · ' + count + ' sold · ' + gold + ' Gold · ' + gems + ' Gems');
        return;
    }
    const data = await api('items');
    if (request !== generation) return;
    context = data;
    if(section==='Manage categories'){categoryManager(data);return;}
    if(cursor!==undefined)marketCategory281=cursor||'';
    if(!data.categories.includes(marketCategory281))marketCategory281='';
    if(!heroes281().some(h=>String(h.id)===marketHero281))marketHero281='';
    const filterRow=node(view,'div');filterRow.className='fields marketFilters281';
    const categoryLabel=node(filterRow,'label','Category');
    const categoryFilter=node(categoryLabel,'select');categoryFilter.setAttribute('aria-label','Filter by category');categoryFilter.add(new Option('All categories',''));data.categories.forEach(c=>categoryFilter.add(new Option(c,c)));
    categoryFilter.value=marketCategory281;
    const heroLabel=node(filterRow,'label','Hero');
    const heroFilter=node(heroLabel,'select');heroFilter.setAttribute('aria-label','Filter hero skins by hero');
    heroFilter.add(new Option('All heroes',''));heroes281().forEach(h=>heroFilter.add(new Option(h.name,String(h.id))));
    heroFilter.value=marketHero281;
    const grid = node(view, 'div');
    grid.className = 'cards';
    const filters = {'Discounts': 'discount', 'Scheduled releases': 'release', 'Limited editions': 'expires'};
    const filter = filters[section];
    if (filter) action(view, 'Manage all items', () => show('Manage items'));
    function drawItems281(){
        const skinCategory=heroCategory281(marketCategory281);
        heroLabel.hidden=!skinCategory;
        grid.replaceChildren();
        for (const item of data.items.filter(item => !defaultSkin281(item)&&Boolean(item.retired) === (section === 'Deleted items') &&
            (!filter || item[filter]) && (!marketCategory281||item.category===marketCategory281)&&
            (!skinCategory||marketHero281===''||String(item.hero)===marketHero281))) {
        const box = card(grid, item);
        node(box, 'p', item.retired ? 'Deleted — owners retain access' : item.available && data.category_details.find(c=>c.name===item.category)?.enabled ? 'On sale' : item.published ? 'Outside availability window' : 'Hidden');
        if (item.release) node(box, 'p', 'Release: ' + new Date(item.release).toLocaleString());
        if (item.expires) node(box, 'p', 'Expires: ' + new Date(item.expires).toLocaleString());
        const controls = node(box, 'div');
        controls.className = 'actions';
        if (item.retired) action(controls, 'Restore item', () => lifecycle(item, false));
        else {
            action(controls, section === 'Currency pricing' ? 'Edit prices' : 'Edit item', () => editor(item));
            action(controls, 'Delete item', () => lifecycle(item, true)).className = 'danger';
        }
    }
        if (!grid.children.length) node(grid, 'p', 'No items in this section.');
    }
    categoryFilter.onchange=()=>{marketCategory281=categoryFilter.value;rememberMarket281();drawItems281();};
    heroFilter.onchange=()=>{marketHero281=heroFilter.value;rememberMarket281();drawItems281();};
    drawItems281();
}

async function open() {
    context = await api('session2781', undefined, undefined, true);
    $('login').hidden = true;
    $('workspace').hidden = false;
    if(String(context.player)!=='6'){
        for(const button of $('navigation').children)if(['VIP Management','Gold Purchase Management'].includes(button.textContent))button.hidden=true;
        if(['VIP Management','Gold Purchase Management'].includes(selected))selected='Dashboard';
    }else for(const button of $('navigation').children)if(['VIP Management','Gold Purchase Management'].includes(button.textContent))button.hidden=false;
    try { sessionStorage.removeItem(pendingSection260); } catch {}
    await show(selected);
}

$('signIn').onclick = () => { try { sessionStorage.setItem(pendingSection260,selected); } catch {} window.location.assign('/admin/oauth/start'); };
for (const section of sections) action($('navigation'), section, () => show(section));
async function connectAdmin() {
    if (opening) return;
    opening = true;
    retryAdmin.hidden = true;
    $('login').hidden = true;
    $('workspace').hidden = true;
    statusLine.textContent = 'Connecting to Admin Centre… The server may need a moment to wake up.';
    try {
        await open();
        statusLine.textContent = '';
    } catch (error) {
        if (error.status === 401 || error.status === 403) {
            signedOut();
            if (error.status === 403) statusLine.textContent = 'Access denied. Sign in using an authorized Google account.';
        } else {
            // Distinguish temporary outage from unauthorized access. A successful
            // session check keeps navigation usable if one admin section fails.
            statusLine.textContent = error.message || 'Admin Centre temporarily unavailable.';
            retryAdmin.hidden = false;
        }
    } finally { opening = false; }
}
retryAdmin.onclick = connectAdmin;
connectAdmin();

async function vipManager269(request) {
    const data=await api('vip269');
    if(request!==generation)return;
    const summary=data.summary, pound=p=>new Intl.NumberFormat('en-GB',{style:'currency',currency:'GBP'}).format(p/100);
    const date=seconds=>seconds?new Date(seconds*1000).toLocaleString('en-GB'):'—';
    const instant=value=>value?new Date(value).toLocaleString('en-GB'):'—';
    const planName=p=>({founding:'Founding VIP',monthly:'Monthly VIP',quarterly:'Quarterly VIP',annual:'Annual VIP'})[p]||p;
    function link(parent,label,url){
        const a=node(parent,'a',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';a.className='vipLink269';return a;
    }
    node(view,'p','LIVE · Real-money subscriptions only. Sandbox memberships are excluded.');
    const metrics=node(view,'div');metrics.className='cards vipMetrics269';
    for(const [label,value] of [
        ['Active memberships',summary.active],['Founding places remaining',Math.max(0,100-summary.founding)+'/100'],
        ['Pending checkouts',summary.pending],['Paid invoices · all time',summary.paid],
        ['Gross invoiced · all time',pound(summary.pence)]
    ]){
        const card=node(metrics,'article');node(card,'h3',label);node(card,'strong',value);
    }
    node(view,'p','Gross invoiced is before refunds, fees and settlement adjustments; it is not your payout.');
    const control=node(view,'article');node(control,'h3','Checkout availability');
    const modes={closed:'Closed to new purchases',owner:'Owner only · real money',public:'Public · Google-linked players'};
    const current=node(control,'p',modes[summary.checkout_mode]);current.className='vipMode269 '+summary.checkout_mode;
    if(data.emergency_closed)node(control,'p','Emergency close is active in Render. The saved mode is '+modes[data.stored_mode]+'.');
    if(!summary.configured)node(control,'p','Live Stripe keys are not configured. New checkout is blocked regardless of the saved mode.');
    node(control,'p','Last saved: '+instant(data.changed)+'. Closing checkout does not cancel paid memberships, renewals or Checkout links already issued by Stripe.');
    let chosen='closed';
    const mode=node(control,'select');mode.setAttribute('aria-label','New checkout availability');
    for(const [value,name] of Object.entries(modes))mode.add(new Option(name,value));
    mode.value='closed';
    const confirmations=node(control,'div');confirmations.hidden=true;
    const checkbox=label=>{
        const wrap=node(confirmations,'label');wrap.className='vipCheck269';
        const input=node(wrap,'input');input.type='checkbox';node(wrap,'span',label);return input;
    };
    const account=checkbox('Stripe live account and Managed Payments are enabled and ready to accept real payments.');
    const policies=checkbox('I reviewed the public HOTEM legal and support pages, billing and cancellation terms, and live customer portal.');
    const webhook=checkbox('I confirmed the live snapshot webhook and matching signing secret in Render, with all required events.');
    const label=node(confirmations,'label');
    const phraseLabel=node(label,'span','Confirmation phrase');
    const phrase=node(label,'input');phrase.type='text';phrase.autocomplete='off';phrase.maxLength=40;
    const localStatus=node(control,'p','');localStatus.setAttribute('role','status');
    const apply=node(control,'button','Close new checkout');apply.type='button';apply.className='danger';
    mode.onchange=()=>{
        chosen=mode.value;confirmations.hidden=chosen==='closed';
        phrase.value='';account.checked=policies.checked=webhook.checked=false;
        phrase.placeholder=chosen==='owner'?'ENABLE OWNER CHECKOUT':'ENABLE PUBLIC CHECKOUT';
        phraseLabel.textContent='Type '+phrase.placeholder+' to confirm';
        apply.textContent=chosen==='closed'?'Close new checkout':chosen==='owner'?'Enable owner checkout':'Open public checkout';
    };
    apply.onclick=async ()=>{
        if(chosen==='closed'&&!await RoyalDialog293.confirm('Stop creating new VIP checkouts? Existing Stripe checkout links and subscriptions are not canceled.'))return;
        if(chosen!=='closed'&&(!account.checked||!policies.checked||!webhook.checked||phrase.value.trim()!==phrase.placeholder)){
            localStatus.textContent='Complete all readiness confirmations and enter the exact displayed phrase.';return;
        }
        apply.disabled=true;statusLine.textContent='Saving checkout availability…';
        try{
            await api('vip269/mode',{mode:chosen,expected_revision:data.revision,confirmation:phrase.value.trim(),account_ready:account.checked,policies_ready:policies.checked,webhook_ready:webhook.checked});
            if(request===generation){await show('VIP Management');statusLine.textContent='Checkout availability saved.';}
        }catch(e){localStatus.textContent=e.message;statusLine.textContent=e.message;}finally{apply.disabled=false;}
    };
    const diagnostic=node(view,'article');node(diagnostic,'h3','Stripe live diagnostics');
    node(diagnostic,'p',summary.configured?'Live key and signing-secret formats present. Provider checks are not yet run.':'Live billing configuration missing or invalid.');
    const diagResults=node(diagnostic,'div');
    action(diagnostic,'Verify live Stripe prices & webhook',async()=>{
        diagResults.replaceChildren();node(diagResults,'p','Checking Stripe…');
        try{
            const d=await api('vip269/diagnostics');
            if(request!==generation)return;
            diagResults.replaceChildren();
            node(diagResults,'p','Checked: '+date(d.checked_at));
            node(diagResults,'p','Live API key format: '+(d.key_live?'Present':'Missing or not live')+' · Webhook signing secret format: '+(d.secret_present?'Present':'Missing'));
            for(const p of d.prices){
                const line=node(diagResults,'div');line.className='vipResult269';
                node(line,'strong',planName(p.plan)+' · '+pound(p.amount)+' / '+(p.interval_count===1?'':p.interval_count+' ')+p.interval);
                const detail=node(line,'p',(p.ok?'PASS — ':'NOT VERIFIED — ')+p.detail);detail.className=p.ok?'vipPass269':'vipWarn269';
            }
            node(diagResults,'p','Webhook endpoint: '+d.webhook.detail);
            if(d.webhook.missing?.length)node(diagResults,'p','Missing required events: '+d.webhook.missing.join(', '));
            if(d.prices_ok)node(diagResults,'p','All four live prices passed. Account activation, signing-secret match and payment success are separate checks.');
        }catch(e){diagResults.replaceChildren();node(diagResults,'p',e.message);}
    });
    node(diagnostic,'p','Webhook URL: '+data.webhook_url);
    node(diagnostic,'p','Accepted signed live events: '+data.event_count+' · Latest: '+instant(data.last_event));
    if(data.event_types.length)node(diagnostic,'p',data.event_types.map(([t,n])=>t+' × '+n).join(' · '));
    const required=node(diagnostic,'details');node(required,'summary','Required Stripe webhook events');
    const list=node(required,'ul');data.expected_events.forEach(t=>node(list,'li',t));
    const links=node(diagnostic,'div');links.className='actions';
    link(links,'Open Stripe Workbench','https://dashboard.stripe.com/workbench/webhooks');
    link(links,'Open Stripe Dashboard','https://dashboard.stripe.com/');
    const records=node(view,'article');node(records,'h3','Subscriptions & payment history');
    node(records,'p','Records from HOTEM’s verified live billing ledger. Open a Stripe invoice to handle eligible refunds or credit notes; HOTEM does not issue refunds directly.');
    const tabs=node(records,'div');tabs.className='actions';
    let record='subscriptions',page=0,serial=0;
    const filter=node(records,'form');filter.className='playerSearch260';
    const playerLabel=node(filter,'label','Player ID (optional)');const player=node(playerLabel,'input');player.type='text';player.inputMode='numeric';player.pattern='[1-9][0-9]{0,18}';
    const submit=node(filter,'button','Search');submit.type='submit';
    const content=node(records,'div');
    async function load(){
        const n=++serial;content.replaceChildren();node(content,'p','Loading records…');
        const params=new URLSearchParams({page:String(page),record});if(player.value.trim())params.set('player',player.value.trim());
        try {
            const response=await api('vip269/records?'+params);
            if(request!==generation||n!==serial)return;
            content.replaceChildren();
            if(!response.rows.length)node(content,'p','No live '+(record==='subscriptions'?'subscription records':'paid invoices')+' found.');
            for(const row of response.rows){
                const item=node(content,'section');item.className='vipRecord269';
                node(item,'h3','Player #'+row.player+' · '+planName(row.plan));
                if(record==='subscriptions'){
                    node(item,'p','Status: '+row.status+(row.cancel_at_end?' · Cancels at period end':'')+' · Paid through: '+date(row.paid_until));
                    node(item,'p','Last updated: '+instant(row.updated));
                    if(row.subscription_id)link(item,'Manage in Stripe','https://dashboard.stripe.com/subscriptions/'+encodeURIComponent(row.subscription_id));
                }else{
                    node(item,'p',pound(row.amount)+' · '+(row.credited?'Full credit recorded':'Paid · full credit not recorded')+' · Paid period ends: '+date(row.paid_until));
                    node(item,'p','First recorded: '+instant(row.received));
                    link(item,'Open invoice / refund in Stripe','https://dashboard.stripe.com/invoices/'+encodeURIComponent(row.id));
                }
                action(item,'Refresh from Stripe',async()=>{
                    await api('vip269/reconcile',{attempt:record==='subscriptions'?row.id:row.attempt,invoice:record==='invoices'?row.id:null});
                    if(request===generation)await show('VIP Management');
                });
            }
            const pagination=node(content,'div');pagination.className='actions';
            if(page>0)action(pagination,'Previous page',()=>{page--;return load();});
            if(response.more)action(pagination,'Next page',()=>{page++;return load();});
        }catch(e){if(request===generation&&n===serial){content.replaceChildren();node(content,'p',e.message);}}
    }
    action(tabs,'Subscribers',()=>{record='subscriptions';page=0;return load();});
    action(tabs,'Paid invoices',()=>{record='invoices';page=0;return load();});
    filter.onsubmit=e=>{e.preventDefault();page=0;load();};
    action(filter,'Clear search',()=>{player.value='';page=0;return load();});
    await load();
}

async function goldManager270(request) {
    const d=await api('gold270');if(request!==generation)return;
    const money=p=>new Intl.NumberFormat('en-GB',{style:'currency',currency:'GBP'}).format(Number(p)/100);
    const date=t=>t?new Date(t).toLocaleString('en-GB'):'—';
    const int=n=>Number(n).toLocaleString('en-GB');
    const link=(p,label,url)=>{const a=node(p,'a',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';a.className='vipLink269';return a;};
    node(view,'p','LIVE · One-time Gold purchases. VIP subscriptions have separate availability, prices, webhook and records.');
    const cards=node(view,'div');cards.className='cards vipMetrics269';
    for(const [label,val] of [['Paid orders',int(d.summary.paid)],['Gross sales',money(d.summary.gross)],['Refunds',money(d.summary.refunded)],['Pending',int(d.summary.pending)],['Failed / expired',int(d.summary.failed)],['Gold issued',int(d.summary.gold_issued)],['Gold reversed',int(d.summary.gold_revoked)],['Gold still to reconcile',int(d.summary.outstanding)]]){
        const c=node(cards,'article');node(c,'h3',label);node(c,'strong',val);
    }
    node(view,'small','Gross sales exclude payout and fee calculations. Existing legacy orders have a migration date where the original creation date was unavailable.');
    const controls=node(view,'article');node(controls,'h3','Gold checkout availability');
    const modes={closed:'Closed',owner:'Owner only · real money',public:'Public · Google-linked players'};
    const current=node(controls,'p',modes[d.effective_mode]);current.className='vipMode269 '+d.effective_mode;
    node(controls,'p','Last changed: '+date(d.changed)+'. Saved mode: '+modes[d.mode]+'. Closing new checkout does not invalidate existing Stripe checkout links or block payment fulfilment.');
    if(!d.configured||d.emergency_closed)node(controls,'p',d.emergency_closed?'Gold emergency close is active in Render.':'Separate live Gold API key / webhook configuration is required.');
    const mode=node(controls,'select');mode.setAttribute('aria-label','New Gold checkout availability');for(const [k,v] of Object.entries(modes))mode.add(new Option(v,k));mode.value='closed';
    const approvals=node(controls,'div');approvals.hidden=true;
    const check=label=>{const l=node(approvals,'label');l.className='vipCheck269';const i=node(l,'input');i.type='checkbox';node(l,'span',label);return i};
    const account=check('The live Stripe account supports one-time Gold purchases, and the product and tax settings are appropriate.');
    const policies=check('I reviewed Gold purchase policy, statutory rights, immediate supply consent, and durable purchase confirmations/receipts.');
    const webhook=check('I confirmed the separate live Gold snapshot webhook, required events and matching signing secret.');
    const label=node(approvals,'label');const labelText=node(label,'span','');const phrase=node(label,'input');phrase.type='text';phrase.autocomplete='off';phrase.maxLength=60;
    const feedback=node(controls,'p');feedback.setAttribute('role','status');
    const apply=node(controls,'button','Close new Gold checkout');apply.type='button';
    mode.onchange=()=>{const open=mode.value!=='closed';approvals.hidden=!open;phrase.value='';account.checked=policies.checked=webhook.checked=false;phrase.placeholder=mode.value==='owner'?'ENABLE OWNER GOLD':'ENABLE PUBLIC GOLD';labelText.textContent='Type '+phrase.placeholder;apply.textContent=open?'Save Gold availability':'Close new Gold checkout';feedback.textContent='';};
    apply.onclick=async()=>{
        if(mode.value!=='closed'&&(!account.checked||!policies.checked||!webhook.checked||phrase.value.trim()!==phrase.placeholder)){feedback.textContent='Complete the confirmations and type the displayed phrase.';return;}
        if(mode.value==='closed'&&!await RoyalDialog293.confirm('Close new Gold checkout? Existing Stripe sessions can still complete.'))return;
        apply.disabled=true;feedback.textContent='Saving…';
        try{await api('gold270/mode',{mode:mode.value,expected_revision:d.revision,confirmation:phrase.value.trim(),account_ready:account.checked,policies_ready:policies.checked,webhook_ready:webhook.checked});if(request===generation)await show('Gold Purchase Management');}
        catch(e){feedback.textContent=e.message;}finally{apply.disabled=false;}
    };
    const packages=node(view,'article');node(packages,'h3','Gold packages');
    node(packages,'p','Existing package amounts and GBP prices are retained. Create matching live, one-time, tax-inclusive Prices in Stripe, then paste the price_ IDs here. Close checkout before changing the catalogue. Disable a package instead of deleting its purchase records.');
    const packageGrid=node(packages,'div');packageGrid.className='cards goldPackages270';
    function packageEditor(p){
        const form=node(packageGrid,'form');form.className='goldPackageAdmin270';
        const field=(label,value,type='text')=>{const l=node(form,'label',label);const i=node(l,'input');i.type=type;i.value=value??'';return i;};
        const goldInput=field('Gold quantity',p.gold,'number');goldInput.min=1;goldInput.max=1000000;goldInput.step=1;goldInput.required=true;goldInput.readOnly=!!p.gold;
        const amount=field('Price in pence (99 = £0.99)',p.amount,'number');amount.min=50;amount.max=100000;amount.required=true;amount.step=1;
        const price=field('Live Stripe Price ID',p.price);price.placeholder='price_…';price.pattern='price_[A-Za-z0-9_]+';
        const enable=node(form,'label','Enabled');enable.className='vipCheck269';const enabled=node(enable,'input');enabled.type='checkbox';enabled.checked=p.enabled??true;
        const save=node(form,'button',p.gold?'Save package':'Add package');save.type='submit';save.disabled=d.mode!=='closed';
        const info=node(form,'p');info.setAttribute('role','status');
        form.onsubmit=async event=>{
            event.preventDefault();if(d.mode!=='closed'||!form.reportValidity())return;
            save.disabled=true;info.textContent='Saving…';
            try{await api('gold270/package',{gold:Number(goldInput.value),amount:Number(amount.value),price:price.value.trim()||null,enabled:enabled.checked,expected_revision:d.revision});if(request===generation)await show('Gold Purchase Management');}
            catch(e){info.textContent=e.message;}finally{save.disabled=false;}
        };
    }
    d.packs.forEach(packageEditor);packageEditor({enabled:true});
    const diagnostic=node(view,'article');node(diagnostic,'h3','Live Gold Stripe diagnostics');
    node(diagnostic,'p','Webhook URL: '+d.webhook_url);node(diagnostic,'p','Signed live events recorded: '+d.webhook.count+' · Last: '+date(d.webhook.last));
    const req=node(diagnostic,'details');node(req,'summary','Required webhook events');const ul=node(req,'ul');d.events.forEach(t=>node(ul,'li',t));
    const links=node(diagnostic,'div');links.className='actions';
    link(links,'Stripe products','https://dashboard.stripe.com/products');link(links,'Stripe Workbench','https://dashboard.stripe.com/workbench/webhooks');
    const results=node(diagnostic,'div');
    action(diagnostic,'Verify live Gold prices & webhook',async()=>{
        results.replaceChildren();node(results,'p','Checking…');
        try{
            const r=await api('gold270/diagnostics');if(request!==generation)return;results.replaceChildren();
            node(results,'p','Separate live Gold key and webhook secret: '+(r.configured?'Configured':'Missing or invalid'));
            for(const p of r.prices){const line=node(results,'div');line.className='vipResult269';node(line,'strong',int(p.gold)+' Gold · '+money(p.amount));const status=node(line,'p',p.enabled?(p.ok?'PASS — ':'NOT VERIFIED — ')+p.detail:'Disabled');status.className=p.ok?'vipPass269':'vipWarn269';}
            node(results,'p',r.webhook.detail);node(results,'p','No live purchase or refund was made. Stripe account activation and successful signed delivery are separate checks.');
        }catch(e){results.replaceChildren();node(results,'p',e.message);}
    });
    const records=node(view,'article');node(records,'h3','Gold purchase history & refunds');
    node(records,'p','Refund money in Stripe Dashboard only. Reconcile verifies the Stripe payment and successful refunds, credits uncredited paid orders, and reverses refunded Gold up to the available wallet balance. Any shortfall stays visible.');
    const filter=node(records,'form');filter.className='playerSearch260';
    const pl=node(filter,'label','Player ID (optional)');const player=node(pl,'input');player.type='text';player.inputMode='numeric';player.pattern='[1-9][0-9]{0,18}';
    const sl=node(filter,'label','Status');const status=node(sl,'select');for(const [v,n] of [['all','All'],['paid','Paid'],['pending','Pending'],['failed','Failed / expired'],['refunded','Refunded']])status.add(new Option(n,v));
    const find=node(filter,'button','Search');find.type='submit';const content=node(records,'div');let page=0,serial=0;
    const load=async()=>{
        const n=++serial;content.replaceChildren();node(content,'p','Loading…');
        const params=new URLSearchParams({page:String(page),status:status.value});if(player.value.trim())params.set('player',player.value.trim());
        try{
            const r=await api('gold270/records?'+params);if(n!==serial||request!==generation)return;content.replaceChildren();
            if(!r.rows.length)node(content,'p','No matching live Gold orders.');
            for(const row of r.rows){
                const item=node(content,'section');item.className='vipRecord269';
                node(item,'h3','Player #'+row.player+' · '+int(row.gold)+' Gold · '+money(row.amount));
                node(item,'p','Status: '+row.state+' · Created: '+date(row.created)+(row.legacy?' (migration date possible)':'')+' · Paid: '+date(row.paid));
                node(item,'p','Order: '+row.id);
                if(row.refunded_pence)node(item,'p','Refunded '+money(row.refunded_pence)+' · Gold reversed '+int(row.revoked_gold)+' · Outstanding '+int(row.outstanding_gold));
                if(row.stripe_intent)link(item,'Open Stripe payment','https://dashboard.stripe.com/payments/'+encodeURIComponent(row.stripe_intent));
                if(row.stripe_session)node(item,'small','Checkout: '+row.stripe_session);
                const note=node(item,'p');note.setAttribute('role','status');
                const b=action(item,'Reconcile payment / refunded Gold',async()=>{
                    if(!await RoyalDialog293.confirm('Verify this order against Stripe and reconcile Gold? No refund will be sent by HOTEM.'))return;
                    try{const result=await api('gold270/reconcile',{order:row.id});note.textContent='Verified: '+result.state+' · Outstanding Gold '+int(result.outstanding_gold);if(request===generation)await show('Gold Purchase Management');}catch(e){note.textContent=e.message;}
                });b.disabled=!d.configured;
            }
            const paging=node(content,'div');paging.className='actions';
            action(paging,'Previous',()=>{if(page>0){page--;return load();}}).disabled=page===0;
            action(paging,'Next',()=>{if(r.more){page++;return load();}}).disabled=!r.more;
        }catch(e){if(n===serial){content.replaceChildren();node(content,'p',e.message);}}
    };
    filter.onsubmit=e=>{e.preventDefault();page=0;load();};load();
}

async function securityManager272(request) {
    const data=await api('security272');
    if(request!==generation)return;
    const panel=node(view,'article');panel.className='card';
    node(panel,'h3','Private online beta');
    node(panel,'p',data.mode==='open'?'Online access: Open to existing eligible players':'Online access: Invite-only');
    node(panel,'p','Invite-only restricts new online matches and verified practice submissions. Offline play, account access and existing billing remain available. Current matches are not interrupted.');
    node(panel,'p','Marking a linked player as a tester blocks new real-money Gold and VIP checkouts for that player, even in Open mode. Existing Checkout links and recurring subscriptions are not cancelled. Tester progress remains on this server.');
    const mode=node(panel,'select');for(const [v,t] of [['open','Open'],['invite_only','Invite-only']]){const o=node(mode,'option',t);o.value=v;}
    mode.value=data.mode;mode.setAttribute('aria-label','Online access mode');
    const phrase=node(panel,'input');phrase.placeholder='Type OPEN or INVITE ONLY';phrase.setAttribute('aria-label','Confirm access mode');
    action(panel,'Save online access',async()=>{
        const expected=mode.value==='open'?'OPEN':'INVITE ONLY';
        if(phrase.value.trim()!==expected)throw Error('Type '+expected+' to confirm.');
        if(mode.value==='invite_only'&&!await RoyalDialog293.confirm('Restrict new online play to the owner and invited players? Existing offline play and billing remain accessible.'))return;
        await api('security272/mode',{mode:mode.value,confirmation:expected,expected_revision:data.revision});
        if(request===generation)await show('Security settings');
    });
    node(panel,'h3','Invited testers ('+data.testers.length+')');
    node(panel,'p','Ask testers to link Google and send you their in-game Player ID. Never ask for login credentials.');
    const id=node(panel,'input');id.placeholder='Player ID';id.inputMode='numeric';id.setAttribute('aria-label','Tester Player ID');
    action(panel,'Add tester',async()=>{
        if(!/^[1-9][0-9]{0,18}$/.test(id.value.trim()))throw Error('Enter the numeric Player ID.');
        await api('security272/tester',{player:id.value.trim(),enabled:true,expected_revision:data.revision});
        if(request===generation)await show('Security settings');
    });
    for(const player of data.testers){
        const row=node(panel,'div');row.className='toolbar';node(row,'span','Player #'+player);
        action(row,'Remove',async()=>{
            if(!await RoyalDialog293.confirm('Remove tester #'+player+'? Normal purchase eligibility will return; invite-only online access will end for new sessions.'))return;
            await api('security272/tester',{player,enabled:false,expected_revision:data.revision});
            if(request===generation)await show('Security settings');
        });
    }
    const metrics=node(view,'article');node(metrics,'h3','Security diagnostics');
    node(metrics,'p','Rejected requests since this server worker started. These are signals, not proof of cheating; no automated bans.');
    for(const [key,label] of Object.entries({
        http_rate_limited:'HTTP rate limits',credential_rate_limited:'Account request limits',
        http_size_limited:'Oversized requests',invalid_http_request:'Invalid requests',
        socket_rate_limited:'Connection rate limits',socket_capacity_limited:'Connection capacity limits',
        socket_origin_rejected:'Disallowed browser origins',socket_message_rejected:'Invalid or oversized socket messages',invalid_game_message:'Invalid game messages',
        invalid_rank_move:'Invalid or replayed ranked moves',match_search_limited:'Match search work limits'
    }))node(metrics,'p',label+': '+(data.counters[key]||0));
    action(metrics,'Refresh security diagnostics',()=>show('Security settings'));
}

async function betaTesters298(request) {
    const data=await api('beta298');if(request!==generation)return;
    const states={pending:'Pending',approved:'Approved',invited:'Invited',installed:'Installation reported',rejected:'Rejected'};
    const rows=data.rows||[];
    const totals=node(view,'div');totals.className='beta298Totals';
    for(const [label,count] of [['Applications',rows.length],['Approved / invited / installed',rows.filter(r=>['approved','invited','installed'].includes(r.status)).length],['Installation reported',rows.filter(r=>r.status==='installed').length]]){
        const tile=node(totals,'div');node(tile,'strong',String(count));node(tile,'span',label);
    }
    node(view,'p','Status is managed manually. These counts are not verified Google Play opt-ins or proof of the 14-day requirement. Check the official Play Console separately.');
    const tools=node(view,'div');tools.className='actions';
    const exportLink=node(tools,'a','Export Google Play email CSV');exportLink.href='/admin/api/beta298/csv';exportLink.download='HOTEM_Beta_Testers.csv';exportLink.className='beta298Export';
    action(tools,'Refresh applications',()=>show('Beta Testers'));
    node(view,'p','CSV includes approved, invited and installation-reported HOTEM applicants. Uploading a CSV replaces the selected Play Console email list; merge any existing external testers before uploading. Only send invitations after adding their email to the closed testing track.');
    const filters=node(view,'div');filters.className='beta298Filters';
    const search=node(filters,'input');search.type='search';search.placeholder='Search player ID, username or email';search.setAttribute('aria-label','Search beta applications');
    const select=node(filters,'select');select.setAttribute('aria-label','Filter beta applications');const all=node(select,'option','All statuses');all.value='';
    for(const [k,v] of Object.entries(states)){const o=node(select,'option',v);o.value=k}
    const list=node(view,'div');
    function draw(){
        list.replaceChildren();const q=search.value.trim().toLowerCase();
        const filtered=rows.filter(r=>(!select.value||r.status===select.value)&&(!q||[r.player,r.username,r.email].some(x=>String(x||'').toLowerCase().includes(q))));
        for(const r of filtered){
            const article=node(list,'article');article.className='beta298Record';
            node(article,'h3',`Player #${r.player}${r.username?' · '+r.username:''}`);
            node(article,'p',r.email);node(article,'p',states[r.status]||r.status);
            node(article,'small','Registered '+new Date(r.registered_at).toLocaleString()+' · Submitted email (not independently verified)');
            if(r.device)node(article,'p','Device: '+r.device);
            if(r.invited_at)node(article,'p','Invitation status recorded '+new Date(r.invited_at).toLocaleString());
            if(r.installed_at)node(article,'p','Installation status recorded '+new Date(r.installed_at).toLocaleString());
            if(r.feedback){const d=node(article,'details');node(d,'summary','Latest tester feedback');node(d,'p',r.feedback);}
            const controls=node(article,'div');controls.className='actions';
            const state=node(controls,'select');state.setAttribute('aria-label','Status for player '+r.player);
            for(const [k,v] of Object.entries(states)){const o=node(state,'option',v);o.value=k;o.selected=k===r.status;}
            action(controls,'Save status',async()=>{if(state.value===r.status)return;await api('beta298/manage',{player:r.player,action:state.value});await show('Beta Testers');});
            if(['approved','invited','installed'].includes(r.status)){
                const invite=node(controls,'a','Compose invitation email');
                const body='Thank you for registering for HOTEM: Arrows closed testing. Please use the Google Play account you registered with.\n\nJoin: https://play.google.com/apps/testing/com.hotem.arrows\n\nOpt in, install and actively test the game, and remain opted in for at least 14 consecutive days. Please report issues in the game or to hotemarrows@gmail.com.\n\nHOTEM: Arrows';
                invite.href='mailto:'+encodeURIComponent(r.email)+'?subject='+encodeURIComponent('HOTEM: Arrows closed beta invitation')+'&body='+encodeURIComponent(body);invite.className='beta298Export';invite.title='Opens your email client; does not send or change status';
            }
            if(r.reward_granted_at)node(article,'p','✓ Founding Tester pack awarded '+new Date(r.reward_granted_at).toLocaleString()).className='beta299Granted';
            else if(['approved','invited','installed'].includes(r.status)){
                action(controls,'Award Founding Tester pack',async()=>{
                    if(!await RoyalDialog293.confirm('Award 1,000 Gold, 100 Gems, the permanent Founding Tester border, Beta Tester title and Legendary badge to player #'+r.player+'? Confirm you have verified genuine testing activity, not merely an install, opt-in, rating or review. This is a permanent one-time award.',{title:'Verify genuine testing',accept:'Award reward pack'}))return;
                    const result=await api('beta298/reward299',{player:r.player,genuine_participation:true});
                    await show('Beta Testers');statusLine.textContent=result.granted?'Founding Tester reward pack awarded.':'This player already received the reward pack.';
                }).className='beta299Award';
            }
            action(controls,'Delete registration',async()=>{if(!await RoyalDialog293.confirm('Delete this tester registration and feedback? Remove their email from the Google Play tester list separately if needed.'))return;await api('beta298/manage',{player:r.player,action:'delete'});await show('Beta Testers');}).className='danger';
        }
        if(!filtered.length)node(list,'p','No matching beta applications.');
    }
    search.oninput=draw;select.onchange=draw;draw();
}
