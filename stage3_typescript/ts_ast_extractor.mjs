/**
 * Batch C1: Official TypeScript Compiler API AST & Span Extractor (`stage3_typescript/`).
 *
 * Parses real TypeScript (.ts/.tsx) source files via `ts.createSourceFile` (TypeScript 5.x)
 * and emits:
 *   1. Exact top-level declaration byte spans (for complement-span framing / Case D detection)
 *   2. Normalized function AST JSON (params, statements, expressions, object spread origins)
 *      lowered directly into RDC's frozen `z3_verifier.py`.
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);

function loadTypeScript() {
  const candidates = [
    'typescript',
    path.join(process.env.HOME || '', '.volta/tools/image/packages/typescript/lib/node_modules/typescript'),
    '/usr/local/lib/node_modules/typescript',
    '/opt/homebrew/lib/node_modules/typescript',
  ];
  for (const cand of candidates) {
    try {
      return require(cand);
    } catch (_) {}
  }
  throw new Error('Could not locate TypeScript compiler API module');
}

const ts = loadTypeScript();

function opName(kind) {
  const map = {
    [ts.SyntaxKind.QuestionQuestionToken]: 'NULLISH',
    [ts.SyntaxKind.BarBarToken]: 'OR',
    [ts.SyntaxKind.AmpersandAmpersandToken]: 'AND',
    [ts.SyntaxKind.EqualsEqualsEqualsToken]: 'EQ',
    [ts.SyntaxKind.EqualsEqualsToken]: 'EQ',
    [ts.SyntaxKind.ExclamationEqualsEqualsToken]: 'NE',
    [ts.SyntaxKind.ExclamationEqualsToken]: 'NE',
    [ts.SyntaxKind.LessThanToken]: 'LT',
    [ts.SyntaxKind.LessThanEqualsToken]: 'LE',
    [ts.SyntaxKind.GreaterThanToken]: 'GT',
    [ts.SyntaxKind.GreaterThanEqualsToken]: 'GE',
    [ts.SyntaxKind.PlusToken]: 'ADD',
    [ts.SyntaxKind.MinusToken]: 'SUB',
    [ts.SyntaxKind.AsteriskToken]: 'MUL',
  };
  return map[kind] || ts.SyntaxKind[kind];
}

function emitExpr(node, sf) {
  if (!node) return null;
  while (ts.isParenthesizedExpression(node) || ts.isAsExpression(node) || ts.isNonNullExpression(node)) {
    node = node.expression;
  }
  if (ts.isIdentifier(node)) {
    if (node.text === 'undefined') return { node: 'null' };
    return { node: 'ident', name: node.text };
  }
  if (node.kind === ts.SyntaxKind.NullKeyword) return { node: 'null' };
  if (node.kind === ts.SyntaxKind.TrueKeyword) return { node: 'bool', value: true };
  if (node.kind === ts.SyntaxKind.FalseKeyword) return { node: 'bool', value: false };
  if (ts.isNumericLiteral(node)) return { node: 'int', value: Number(node.text) };
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
    return { node: 'string', value: node.text };
  }
  if (ts.isPrefixUnaryExpression(node)) {
    if (node.operator === ts.SyntaxKind.ExclamationToken) {
      return { node: 'unary', op: 'NOT', expr: emitExpr(node.operand, sf) };
    }
    if (node.operator === ts.SyntaxKind.MinusToken) {
      return { node: 'unary', op: 'NEG', expr: emitExpr(node.operand, sf) };
    }
  }
  if (ts.isBinaryExpression(node)) {
    if (node.operatorToken.kind === ts.SyntaxKind.EqualsToken) {
      return { node: 'assign', lhs: emitExpr(node.left, sf), rhs: emitExpr(node.right, sf) };
    }
    return {
      node: 'binary',
      op: opName(node.operatorToken.kind),
      left: emitExpr(node.left, sf),
      right: emitExpr(node.right, sf),
    };
  }
  if (ts.isConditionalExpression(node)) {
    return {
      node: 'ternary',
      cond: emitExpr(node.condition, sf),
      then: emitExpr(node.whenTrue, sf),
      else: emitExpr(node.whenFalse, sf),
    };
  }
  if (ts.isPropertyAccessExpression(node)) {
    return { node: 'member', target: emitExpr(node.expression, sf), member: node.name.text };
  }
  if (ts.isCallExpression(node)) {
    return {
      node: 'call',
      select: emitExpr(node.expression, sf),
      args: node.arguments.map((a) => emitExpr(a, sf)),
    };
  }
  if (ts.isObjectLiteralExpression(node)) {
    const spreads = [];
    const props = {};
    for (const p of node.properties) {
      if (ts.isSpreadAssignment(p)) {
        spreads.push(emitExpr(p.expression, sf));
      } else if (ts.isPropertyAssignment(p)) {
        const key = ts.isIdentifier(p.name) || ts.isStringLiteral(p.name) ? p.name.text : p.name.getText(sf);
        props[key] = emitExpr(p.initializer, sf);
      } else if (ts.isShorthandPropertyAssignment(p)) {
        props[p.name.text] = { node: 'ident', name: p.name.text };
      }
    }
    return { node: 'object', spreads, props };
  }
  if (ts.isNewExpression(node)) {
    return {
      node: 'new',
      class: node.expression.getText(sf),
      args: (node.arguments || []).map((a) => emitExpr(a, sf)),
    };
  }
  return { node: 'other_expr', kind: ts.SyntaxKind[node.kind] };
}

function emitStmt(st, sf) {
  if (!st) return null;
  if (ts.isBlock(st)) {
    return { node: 'block', stmts: st.statements.map((s) => emitStmt(s, sf)).filter(Boolean) };
  }
  if (ts.isVariableStatement(st)) {
    const stmts = st.declarationList.declarations.map((d) => ({
      node: 'var_decl',
      name: ts.isIdentifier(d.name) ? d.name.text : d.name.getText(sf),
      init: d.initializer ? emitExpr(d.initializer, sf) : null,
    }));
    return stmts.length === 1 ? stmts[0] : { node: 'block', stmts };
  }
  if (ts.isIfStatement(st)) {
    return {
      node: 'if',
      cond: emitExpr(st.expression, sf),
      then: emitStmt(st.thenStatement, sf),
      else: st.elseStatement ? emitStmt(st.elseStatement, sf) : null,
    };
  }
  if (ts.isReturnStatement(st)) {
    return { node: 'return', expr: st.expression ? emitExpr(st.expression, sf) : null };
  }
  if (ts.isThrowStatement(st)) {
    return { node: 'throw', expr: emitExpr(st.expression, sf) };
  }
  if (ts.isExpressionStatement(st)) {
    return { node: 'expr_stmt', expr: emitExpr(st.expression, sf) };
  }
  return { node: 'other_stmt', kind: ts.SyntaxKind[st.kind] };
}

function extractFile(filePath) {
  const src = fs.readFileSync(filePath, 'utf8');
  const sf = ts.createSourceFile(filePath, src, ts.ScriptTarget.ES2022, true, ts.ScriptKind.TS);
  const functions = [];
  const topSpans = [];

  for (const st of sf.statements) {
    const start = st.getStart(sf);
    const end = st.getEnd();
    if (ts.isFunctionDeclaration(st) && st.name) {
      const name = st.name.text;
      topSpans.push({ name, kind: 'function', start, end });
      functions.push({
        name,
        start_line: sf.getLineAndCharacterOfPosition(start).line + 1,
        end_line: sf.getLineAndCharacterOfPosition(end).line + 1,
        params: st.parameters.map((p) => ({ name: p.name.getText(sf) })),
        body: emitStmt(st.body, sf),
      });
    } else if (ts.isVariableStatement(st)) {
      for (const d of st.declarationList.declarations) {
        if (ts.isIdentifier(d.name) && d.initializer && (ts.isArrowFunction(d.initializer) || ts.isFunctionExpression(d.initializer))) {
          const name = d.name.text;
          const fn = d.initializer;
          topSpans.push({ name, kind: 'arrow_function', start, end });
          const bodyAst = ts.isBlock(fn.body)
            ? emitStmt(fn.body, sf)
            : { node: 'block', stmts: [{ node: 'return', expr: emitExpr(fn.body, sf) }] };
          functions.push({
            name,
            start_line: sf.getLineAndCharacterOfPosition(start).line + 1,
            end_line: sf.getLineAndCharacterOfPosition(end).line + 1,
            params: fn.parameters.map((p) => ({ name: p.name.getText(sf) })),
            body: bodyAst,
          });
        }
      }
    }
  }
  return { file: filePath, functions, top_spans: topSpans };
}

const files = process.argv.slice(2);
const out = { files: files.map(extractFile) };
process.stdout.write(JSON.stringify(out));
