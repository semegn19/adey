import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import ts from 'typescript';

const SRC_DIR = fileURLToPath(new URL('../src/', import.meta.url));
const messages = JSON.parse(readFileSync(join(SRC_DIR, 'lib/ui-translations.json'), 'utf8'));
const prototypeSource = readFileSync(join(SRC_DIR, 'lib/prototype-content.ts'), 'utf8');
const exported = {};
new Function('exports', ts.transpile(prototypeSource, { module: ts.ModuleKind.CommonJS }))(exported);

function walkSourceFiles(dir) {
  const results = [];
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) {
      results.push(...walkSourceFiles(full));
    } else if (full.endsWith('.ts') || full.endsWith('.tsx')) {
      results.push(full);
    }
  }
  return results;
}

test('all five prototype languages have complete built-in copy and UI translations', () => {
  assert.deepEqual(exported.languages.map((l) => l.code), ['en', 'am', 'om', 'ti', 'so']);
  for (const [key, values] of Object.entries(exported.copy)) {
    assert.equal(values.length, 5, key);
    for (const [i, value] of values.entries()) {
      assert.ok(value.trim(), key);
      if (i && key !== 'emergencySosTab') {
        assert.notEqual(value, values[0], `${key} must not silently use English`);
      }
    }
  }
  const sameOmAllowed = new Set(['SMS', 'SOS', 'Afaan Oromoo', 'Adey']);
  const sameSoAllowed = new Set(['SMS', 'SOS', 'Afaan Oromoo', 'Addis Ababa', 'Adey']);
  const noEthiopicAllowed = new Set(['SMS', 'SOS']);
  const params = (s) => s.match(/\{\w+\}/g)?.sort() || [];

  for (const [key, values] of Object.entries(messages)) {
    assert.equal(values.length, 4, key);
    assert.ok(values.every((v) => typeof v === 'string' && v.trim()), key);
    for (const translated of values) {
      assert.deepEqual(params(translated), params(key), key);
    }
    if (/[a-zA-Z]{3,}/.test(key)) {
      if (!noEthiopicAllowed.has(key)) {
        assert.match(values[0], /[\u1200-\u137F]/, `Amharic missing Ethiopic script for: ${key}`);
        assert.match(values[2], /[\u1200-\u137F]/, `Tigrigna missing Ethiopic script for: ${key}`);
      }
      if (!sameOmAllowed.has(key)) {
        assert.notEqual(values[1], key, `Afaan Oromoo matches English for: ${key}`);
      }
      if (!sameSoAllowed.has(key)) {
        assert.notEqual(values[3], key, `Somali matches English for: ${key}`);
      }
    }
  }
});

test('literal tr and translate calls across app and components resolve in ui-translations', () => {
  const files = [
    ...walkSourceFiles(join(SRC_DIR, 'app')),
    ...walkSourceFiles(join(SRC_DIR, 'components')),
  ];
  for (const file of files) {
    const kind = file.endsWith('.tsx') ? ts.ScriptKind.TSX : ts.ScriptKind.TS;
    const ast = ts.createSourceFile(file, readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true, kind);
    function visit(node) {
      if (ts.isCallExpression(node)) {
        const callee = node.expression.getText(ast);
        const arg0 = node.arguments[0];
        if ((callee === 'tr' || callee === 'translate') && arg0 && ts.isStringLiteral(arg0)) {
          assert.ok(messages[arg0.text], `${file}: missing ui-translations key ${JSON.stringify(arg0.text)}`);
        }
      }
      ts.forEachChild(node, visit);
    }
    visit(ast);
  }
});

test('i18n labels, page guides, verified helplines, and auth messages resolve cleanly across all 5 languages', () => {
  const i18nAst = ts.createSourceFile(
    'i18n.ts',
    readFileSync(join(SRC_DIR, 'lib/i18n.ts'), 'utf8'),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TS,
  );
  function visitI18n(node) {
    if (
      ts.isVariableDeclaration(node) &&
      node.name.getText(i18nAst) === 'labels' &&
      node.initializer &&
      ts.isObjectLiteralExpression(node.initializer)
    ) {
      for (const prop of node.initializer.properties) {
        if (ts.isPropertyAssignment(prop) && ts.isStringLiteral(prop.initializer)) {
          const eng = prop.initializer.text;
          const inCopy = Object.values(exported.copy).find((v) => v[0] === eng);
          assert.ok(inCopy || messages[eng], `i18n label missing translation: ${eng}`);
        }
      }
    }
    ts.forEachChild(node, visitI18n);
  }
  visitI18n(i18nAst);

  const pgAst = ts.createSourceFile(
    'page-guides.ts',
    readFileSync(join(SRC_DIR, 'lib/page-guides.ts'), 'utf8'),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TS,
  );
  function visitPg(node) {
    if (ts.isPropertyAssignment(node) && ts.isIdentifier(node.name)) {
      const prop = node.name.text;
      if (['title', 'whatItIs', 'label'].includes(prop) && ts.isStringLiteral(node.initializer)) {
        assert.ok(messages[node.initializer.text], `page-guides ${prop}: ${node.initializer.text}`);
      } else if (prop === 'mainActions' && ts.isArrayLiteralExpression(node.initializer)) {
        for (const el of node.initializer.elements) {
          if (ts.isStringLiteral(el)) {
            assert.ok(messages[el.text], `page-guides action: ${el.text}`);
          }
        }
      }
    }
    ts.forEachChild(node, visitPg);
  }
  visitPg(pgAst);

  const vhAst = ts.createSourceFile(
    'verified-helplines.ts',
    readFileSync(join(SRC_DIR, 'lib/verified-helplines.ts'), 'utf8'),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TS,
  );
  function visitVh(node) {
    if (ts.isPropertyAssignment(node) && ts.isIdentifier(node.name)) {
      const prop = node.name.text;
      if (['label', 'operator', 'languages', 'notes'].includes(prop) && ts.isStringLiteral(node.initializer)) {
        assert.ok(messages[node.initializer.text], `verified-helplines ${prop}: ${node.initializer.text}`);
      }
    }
    ts.forEachChild(node, visitVh);
  }
  visitVh(vhAst);

  const authAst = ts.createSourceFile(
    'auth-validation.ts',
    readFileSync(join(SRC_DIR, 'lib/auth-validation.ts'), 'utf8'),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TS,
  );
  function visitAuth(node) {
    if (ts.isReturnStatement(node) && node.expression && ts.isStringLiteral(node.expression)) {
      assert.ok(messages[node.expression.text], `authErrorMessage missing translation: ${node.expression.text}`);
    }
    if (ts.isCallExpression(node) && node.arguments[1] && ts.isStringLiteral(node.arguments[1])) {
      assert.ok(messages[node.arguments[1].text], `auth-validation message missing: ${node.arguments[1].text}`);
    }
    ts.forEachChild(node, visitAuth);
  }
  visitAuth(authAst);
});
