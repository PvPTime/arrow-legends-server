'use strict';
const $ = id => document.getElementById(id);
const statusLine = $('status');
const view = $('view');
const sections = ['Dashboard', 'Manage items', 'Deleted items', 'Add new item', 'Manage categories', 'Currency pricing', 'Discounts',
    'Scheduled releases', 'Limited editions', 'Sales statistics', 'Player accounts', 'Game diagnostics', 'Activity history', 'Security settings'];
const game = 'https://spring-queen-3987.kgilaitis.workers.dev/';
let objectUrl;
function discardPreview() {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    objectUrl = undefined;
}
const shortcuts260 = new Map([
    ['marketplace','Manage items'],['players','Player accounts'],['sales','Sales statistics'],
    ['diagnostics','Game diagnostics'],['activity','Activity history'],['dashboard','Dashboard']
]);
const pendingSection260 = 'hotemAdminNavigation260';
function storedSection260() {
    try { return sessionStorage.getItem(pendingSection260); } catch { return null; }
}
const requestedSection260 = shortcuts260.get(location.hash.slice(1)) || storedSection260();
let context, selected = sections.includes(requestedSection260) ? requestedSection260 : sections[0], generation = 0;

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

function signedOut() {
    discardPreview();
    context = null;
    generation++;
    $('login').hidden = false;
    $('workspace').hidden = true;
    view.replaceChildren();
    statusLine.textContent = '';
}

async function api(path, body, type = 'application/json', allowAnonymous = false) {
    const options = {cache: 'no-store'};
    if (body !== undefined) {
        options.method = 'POST';
        options.headers = {'Content-Type': type};
        options.body = type === 'application/json' ? JSON.stringify(body) : body;
    }
    const response = await fetch('/admin/api/' + path, options);
    const data = await response.json();
    if (!response.ok) {
        if (response.status === 401 && !allowAnonymous) signedOut();
        throw Error(typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg || 'Request failed');
    }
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
    node(box, 'p', item.category + ' · ' + item.rarity);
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
    if (!confirm(retired ? `Delete ${item.name} from the marketplace? Existing owners keep access.` : `Restore ${item.name} as unpublished?`)) return;
    await api('item-lifecycle', {id: item.id, revision: item.revision, retired});
    await show(retired ? 'Deleted items' : 'Manage items');
    statusLine.textContent = retired ? 'Item deleted from sale. Owners retain access.' : 'Item restored. Publish it when ready.';
}

function editor(item = {}) {
    discardPreview();
    generation++;
    view.replaceChildren();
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
    const category = select('Category', context.categories, context.categories.includes(item.category)?item.category:context.categories[0]);
    action(form,'Manage categories',()=>show('Manage categories'));
    const hero = select('Hero', ['None','Phoenix','Glacius','Volt','Anubis','Sylvara','Nova','Phantom','Chronos','Titan','Seraphina'], ['None','Phoenix','Glacius','Volt','Anubis','Sylvara','Nova','Phantom','Chronos','Titan','Seraphina'][(item.hero??-1)+1]);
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
        hero: hero.selectedIndex?hero.selectedIndex-1:null, animation:animation.value.trim()||null, free:free.checked,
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
        const box = card(preview, {...data, slot: data.category === 'Music and soundtracks' ? 'music' : '',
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
            await show('Manage items');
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
    if (section === 'Add new item') return editor();
    if (section === 'Security settings') {
        node(view, 'p', 'Signed in as Player #' + context.player + '. Sessions expire after 15 minutes of inactivity or 8 hours total.');
        node(view, 'p', 'Administrator access is controlled by Google account identities in the server configuration. Player #6 has the in-game owner shortcut only when its linked Google identity is allowlisted.');
        action(view, 'Sign out', async () => { await api('logout', {}); signedOut(); });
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
            const label = node(form, 'label', 'Find player by ID');
            const input = node(label, 'input'); input.type='text';input.inputMode='numeric';
            input.pattern='[1-9][0-9]{0,18}';input.placeholder='Player ID';input.value=playerFilter;
            const submit=node(form,'button','Search');submit.type='submit';
            form.onsubmit=e=>{e.preventDefault(); const id=input.value.trim(); show(section,0,id).catch(error=>{statusLine.textContent=error.message;});};
            action(form,'Show all players',()=>show(section));
        }
        const query = new URLSearchParams({after:String(cursor||0)});
        if(playerFilter)query.set('player',playerFilter);
        const rows = await api(history ? 'activity' + (cursor ? '?before=' + cursor : '') : 'players?' + query.toString());
        if (request !== generation) return;
        for (const [id, a, b, c, d, e, f] of rows) {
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
                node(box, 'h3', (a || 'Player') + ' #' + id);
                node(box, 'p', (b ? 'Google linked' : 'Guest') + ' · ' + c + ' Gold · ' + d + ' Gems');
            }
        }
        if (!rows.length) node(view, 'p', 'No entries.');
        if (rows.length === 100 && !playerFilter) action(view, 'Next page', () => show(section, rows.at(-1)[0]));
        if (cursor) action(view, 'First page', () => show(section,0,playerFilter));
        return;
    }
    if (section === 'Sales statistics' || section === 'Dashboard') {
        if (section === 'Dashboard') {
            const data = await api('items');
            if (request !== generation) return;
            node(view, 'p', data.items.filter(item => item.available).length + ' of ' + data.items.length + ' items on sale');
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
    const categoryFilter=node(view,'select');categoryFilter.setAttribute('aria-label','Filter by category');categoryFilter.add(new Option('All categories',''));data.categories.forEach(c=>categoryFilter.add(new Option(c,c)));categoryFilter.value=cursor||'';categoryFilter.onchange=()=>show(section,categoryFilter.value);
    const grid = node(view, 'div');
    grid.className = 'cards';
    const filters = {'Discounts': 'discount', 'Scheduled releases': 'release', 'Limited editions': 'expires'};
    const filter = filters[section];
    if (filter) action(view, 'Manage all items', () => show('Manage items'));
    for (const item of data.items.filter(item => Boolean(item.retired) === (section === 'Deleted items') && (!filter || item[filter]) && (!cursor||item.category===cursor))) {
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

async function open() {
    context = await api('items', undefined, undefined, true);
    $('login').hidden = true;
    $('workspace').hidden = false;
    try { sessionStorage.removeItem(pendingSection260); } catch {}
    await show(selected);
}

$('signIn').onclick = () => { try { sessionStorage.setItem(pendingSection260,selected); } catch {} window.location.assign('/admin/oauth/start'); };
for (const section of sections) action($('navigation'), section, () => show(section));
open().catch(() => signedOut());
