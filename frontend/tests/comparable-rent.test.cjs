// No extra test framework: Node's assert + the existing TypeScript dev dependency.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const Module = require('node:module');
const ts = require('typescript');

const sourcePath = path.resolve(__dirname, '../lib/comparable-rent.ts');
const compiled = ts.transpileModule(fs.readFileSync(sourcePath, 'utf8'), {
  compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.CommonJS },
}).outputText;
const helperModule = new Module(sourcePath, module);
helperModule.filename = sourcePath;
helperModule.paths = module.paths;
helperModule._compile(compiled, sourcePath);
const { comparableRentSummary, validRentAmount } = helperModule.exports;

const sourceRows = JSON.parse(fs.readFileSync(path.resolve(__dirname, '../../data/synthetic/rental_comparables.json'), 'utf8'));
assert.deepEqual(comparableRentSummary(sourceRows), { median: 2400, count: 4 });
const dbRows = sourceRows.map(row => ({ ...row, monthly_rent: `${Number(row.monthly_rent).toFixed(2)}` }));
const result = comparableRentSummary(dbRows);
assert.deepEqual(result, { median: 2400, count: 4 });
assert.equal((2400 / result.median - 1) * 100, 0);
assert.ok(Math.abs((3500 / result.median - 1) * 100 - 45.833333333) < 0.001);
assert.deepEqual(comparableRentSummary([{ monthly_rent: '2300.00' }, { monthly_rent: '' }, { monthly_rent: 'bad' }, { monthly_rent: 2500 }]), { median: 2400, count: 2 });
assert.deepEqual(comparableRentSummary([{ monthly_rent: '' }, { monthly_rent: 'NaN' }, { monthly_rent: null }]), { median: null, count: 0 });
assert.equal(validRentAmount(Infinity), null);
console.log('PASS: comparable medians for synthetic numbers and PostgreSQL decimal strings; invalid data handled safely.');
