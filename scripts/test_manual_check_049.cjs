// Checklist logic test only: this is not a real browser rendering/download test.
const fs = require('fs'), vm = require('vm'), path = require('path'), assert = require('assert');
const meta = JSON.parse(fs.readFileSync('.local/manual-kit-049-latest.json', 'utf8'));
const names = JSON.parse(fs.readFileSync(path.join(meta.work, 'checklist-rows.json'), 'utf8'));
const events = {}, els = {}, downloads = [];
const rows = names.map(name => {
  const select = {value: '미실행', dataset: {}}, area = {value: ''};
  return {dataset: {name}, querySelector: s => s === 'select' ? select : area};
});
for (const id of ['pc', 'os', 'python', 'dpi', 'resolution', 'network', 'overall', 'counts', 'save'])
  els[id] = {value: ['os', 'python', 'network'].includes(id) ? '미확인' : '', addEventListener: (name, fn) => events[id + ':' + name] = fn};
const context = {
  document: {querySelectorAll: () => rows, getElementById: id => els[id], addEventListener: (n, f) => events[n] = f, createElement: () => ({click() { downloads.push(this); }})},
  window: {addEventListener: (n, f) => events['window:' + n] = f}, Blob,
  URL: {createObjectURL: b => (context.exported = b, 'blob:test'), revokeObjectURL: () => {}}, setTimeout: f => f(), Date,
};
vm.createContext(context);
vm.runInContext(fs.readFileSync(path.join(meta.work, 'checklist-script.js'), 'utf8'), context);
assert.equal(names.length, 41);
assert.equal(els.counts.textContent, '미실행 41건');
rows[0].querySelector('select').value = '확인 필요';
rows[0].querySelector('textarea').value = 'QA-합성메모 B0/B1 · RPC는 별도';
events.change();
assert(els.counts.textContent.includes('확인 필요 1건'));
let guarded = false;
events['window:beforeunload']({preventDefault() { guarded = true; }});
assert(guarded);
events['save:click']();
assert.equal(downloads.length, 1);
assert.equal(downloads[0].download, '업무돌이-0.2.49-다른PC-점검결과.txt');
guarded = false;
events['window:beforeunload']({preventDefault() { guarded = true; }});
assert(guarded, 'A download request cannot prove that a file was saved');
(async () => {
  const text = await context.exported.text();
  assert(text.includes('0.2.49') && text.includes('Python 설치 여부: 미확인'));
  assert(text.includes('QA-합성메모 B0/B1 · RPC는 별도'));
  assert.equal((text.match(/상태:/g) || []).length, 41);
  assert.equal((text.match(/상태: 미실행/g) || []).length, 40);
  const page = fs.readFileSync(path.join(meta.kit, '점검표.html'), 'utf8');
  assert.equal((page.match(/<tr data-name=/g) || []).length, 41);
  assert(!page.includes('0.2.32') && !/https?:\/\//.test(page));
  assert(page.includes("connect-src 'none'"));
  fs.writeFileSync(path.join(meta.work, 'checklist-export-test.txt'), text);
  fs.writeFileSync(path.join(meta.work, 'checklist-test-results.json'), JSON.stringify({
    passed: true, rows: 41, initial_all_not_run: true, count_update: true, utf8_txt_export: true,
    unsaved_guard_after_download_request: true, external_resources: false, actual_browser_render_download: false,
  }, null, 2));
  console.log('PASS: 41 initial not-run rows, counters, beforeunload guard, UTF-8 TXT contents; DOM stub only.');
})().catch(error => { console.error(error); process.exitCode = 1; });
