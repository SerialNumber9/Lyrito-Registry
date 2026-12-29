import {cases} from './cases.mjs';
import {operatorFor, reviewFor} from './evidence.mjs';

const el = id => document.getElementById(id);
const reviews = {
  PASS:'Static scan passed', WARN:'Review warnings', BLOCK:'Blocked',
  unavailable:'Review unavailable', changed:'Outside review scope',
  withdrawn:'Withdrawn', quarantined:'Quarantined', archived:'Archived'
};
const meanings = {
  'first-party':['First-party match','This classification applies only to the exact remote URL shown above.'],
  'third-party':['Third-party match','A different party operates this URL. Check who receives your data.'],
  warning:['Warning','MCPOrigin flagged this URL. Review the lookup before connecting.'],
  unconfirmed:['Unconfirmed','The operator has not been confirmed.'],
  not_found:['No operator data','MCPOrigin returned 404 for this URL. This says nothing about the safety of the server.'],
  unavailable:['Lookup unavailable','No usable snapshot for this package and endpoint.'],
  ambiguous:['Ambiguous result','Multiple records could apply. No operator is attributed.'],
  no_exact_match:['No exact match','The endpoint or registry identity differs.'],
  changed:['URL changed','The original operator evidence does not apply to this address.'],
  stale:['Snapshot expired','Fresh evidence is needed before showing operator details.']
};
function fields(id, rows) {
  const list = el(id);
  list.replaceChildren();
  for (const [title, value] of rows) {
    if (!value) continue;
    const row = document.createElement('div');
    for (const [tag, text] of [['dt',title],['dd',value]]) {
      const node = document.createElement(tag);
      node.textContent = text;
      row.append(node);
    }
    list.append(row);
  }
}
const date = value => value && new Date(value).toISOString().slice(0,16).replace('T',' ') + ' UTC';
let selected, changed = false;
const data = {};
function render() {
  const pin = cases[selected];
  const report = data[selected];
  const url = changed ? 'https://example.invalid/mcp/' : pin.url;
  const review = reviewFor(pin,url,report);
  const origin = operatorFor(pin,url,data.feed);
  const matched = ['PASS','WARN','BLOCK'].includes(review);
  for (const id of Object.keys(cases)) {
    if (id === selected) el(id).setAttribute('aria-current','page');
    else el(id).removeAttribute('aria-current');
  }
  el('name').textContent = pin.title;
  el('kind').textContent = pin.kind === 'Plugin' ? 'Bundled in a plugin' : 'MCP configuration';
  el('url').textContent = url;
  el('change').textContent = changed ? 'Restore original URL' : 'Simulate URL change';
  el('change').setAttribute('aria-pressed',String(changed));
  el('review').textContent = reviews[review];
  el('review').className = review === 'PASS' ? 'ok' : 'warn';
  el('scope').textContent = changed ? 'Editing the endpoint changes the configuration. Review it again before use.'
    : !matched ? 'No current review applies to this selection.'
    : pin.kind === 'Plugin' ? 'Covers the pinned GitHub plugin and its bundled MCP configuration.'
    : 'Covers the pinned Azure configuration. The remote service is outside this review.';
  fields('package',matched ? [
    ['Revision',pin.repo.split('/tree/')[1].slice(0,12)],
    ['Package SHA-256',pin.digest.slice(0,12)+'…'],
    ['Checked',report.checked_at]
  ] : []);
  el('report').hidden = changed || review === 'unavailable';
  el('report').href = '../reports/'+pin.id+'/';
  const [label, explanation] = meanings[origin.status];
  el('status').textContent = label;
  el('status').className = origin.status === 'first-party' ? 'ok' : ['warning','changed','stale'].includes(origin.status) ? 'warn' : '';
  el('meaning').textContent = explanation;
  fields('origin',[
    ['Relative to',origin.relativeTo],['Observed',date(origin.readAt)],['Feed generated',date(origin.generatedAt)],
    ['Lookup snapshot',origin.status === 'not_found' && date(data.feed.builtAt)]
  ]);
  el('lookup').hidden = changed;
  el('lookup').href = 'https://mcporigin.dev/v0/lookup?url='+encodeURIComponent(pin.url);
  el('results').setAttribute('aria-busy','false');
}
function select() {
  selected = location.hash === '#azure' ? 'azure' : 'github';
  changed = false;
  render();
}
async function load(path) {
  try {
    const response = await fetch(path,{cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(8000)});
    if (response.ok) return await response.json();
  } catch { /* Keep each evidence source independently optional. */ }
  return null;
}
await Promise.all([
  ...Object.entries(cases).map(async ([id,pin]) => {
    data[id] = await load('../reports/'+pin.id+'/report.json');
  }),
  load('../mcp-origin.json').then(feed => {data.feed = feed;})
]);
select();
window.addEventListener('hashchange',select);
el('change').onclick = () => {changed = !changed; render();};
setInterval(render,60000);
