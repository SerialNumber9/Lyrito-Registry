// Inputs are display data, never installation authority.
const hour = 3600000;
function fresh(value, now, hours) {
  if (typeof value !== 'string' || !/(Z|[+-]\d\d:\d\d)$/.test(value)) return false;
  const age = now - Date.parse(value);
  return age >= -300000 && age <= hours * hour;
}

export function reviewFor(pin, url, report) {
  if (url !== pin.url) return 'changed';
  if (report?.name !== pin.name || report.kind !== pin.kind ||
      report.version_digest !== pin.digest || report.repo_url !== pin.repo ||
      report.report_url !== 'https://serialnumber9.github.io/Lyrito-Registry/reports/' + pin.id + '/') {
    return 'unavailable';
  }
  if (report.availability !== 'listed') {
    return ['withdrawn','quarantined','archived'].includes(report.availability)
      ? report.availability : 'unavailable';
  }
  return ['PASS','WARN','BLOCK'].includes(report.scan) ? report.scan : 'unavailable';
}

export function operatorFor(pin, url, feed, now = Date.now()) {
  const unknown = {status:'unavailable'};
  const stale = {status:'stale'};
  if (url !== pin.url) return {status:'changed'};
  if (feed?.schemaVersion !== 1 || feed.source !== 'https://mcporigin.dev/' ||
      feed.license !== 'CC0-1.0' || !Array.isArray(feed.entries)) return unknown;
  if (!fresh(feed.builtAt, now, 72)) return stale;
  const rows = feed.entries.filter(r => r?.package === pin.name && r.server === pin.server &&
    r.sha256 === pin.digest && r.url === url);
  if (rows.length !== 1) return rows.length ? {status:'ambiguous'} : unknown;
  const e = rows[0].evidence;
  if (e?.status !== 'matched') {
    return ['not_found','ambiguous','stale','no_exact_match'].includes(e?.status)
      ? {status:e.status} : unknown;
  }
  if (!['first-party','third-party','warning','unconfirmed'].includes(e.tier)) return unknown;
  if (!fresh(e.generatedAt, now, 72)) return stale;
  const result = {status:e.tier, generatedAt:e.generatedAt};
  if (['first-party','third-party'].includes(e.tier)) {
    if (!fresh(e.readAt, now, 168)) return stale;
    result.readAt = e.readAt;
    if (typeof e.relativeTo === 'string') result.relativeTo = e.relativeTo;
  }
  return result;
}
