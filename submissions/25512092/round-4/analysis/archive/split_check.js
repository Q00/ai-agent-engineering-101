const fs = require('fs');
const logic_py = fs.readFileSync(process.argv[2], 'utf8').replace(/\r\n?/g, '\n');
const lines = logic_py.split(/(?<=\n)/);
let k = 0, n = 0;
while (k < lines.length && n < logic_py.length / 2) n += lines[k++].length;
const a = lines.slice(0, k).join(''), b = lines.slice(k).join('');
const r = x => JSON.stringify({name: 'restock_list', part: 'logic1', logic_py: x, join: 'logic_py = logic1 + logic2, as is'}).length;
console.log('join ok', a + b === logic_py, 'parts', a.length, b.length, 'resp', r(a), r(b));
