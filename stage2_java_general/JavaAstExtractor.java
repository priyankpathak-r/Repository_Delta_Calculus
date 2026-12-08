import com.sun.source.tree.*;
import com.sun.source.util.*;
import javax.tools.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

/**
 * Standalone OpenJDK 17 AST extractor built directly on jdk.compiler (com.sun.source.tree).
 * Zero external dependencies. Emits structured JSON ASTs with exact byte/line spans for
 * alpha-invariant intra-procedural FF-IR v2 extraction in Python.
 */
public class JavaAstExtractor {

    public static void main(String[] args) throws Exception {
        if (args.length == 0) {
            System.err.println("Usage: java JavaAstExtractor <file1.java> [file2.java ...]");
            System.exit(1);
        }
        JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
        if (compiler == null) {
            throw new IllegalStateException("JDK javac compiler not available");
        }
        StandardJavaFileManager fm = compiler.getStandardFileManager(null, null, StandardCharsets.UTF_8);
        List<File> files = new ArrayList<>();
        for (String a : args) {
            files.add(new File(a));
        }
        Iterable<? extends JavaFileObject> units = fm.getJavaFileObjectsFromFiles(files);
        DiagnosticCollector<JavaFileObject> diags = new DiagnosticCollector<>();
        JavacTask task = (JavacTask) compiler.getTask(null, fm, diags, List.of("-proc:none"), null, units);
        Trees trees = Trees.instance(task);
        SourcePositions pos = trees.getSourcePositions();

        StringBuilder out = new StringBuilder();
        out.append("{\"files\":[");
        boolean firstFile = true;
        for (CompilationUnitTree cu : task.parse()) {
            if (!firstFile) out.append(",");
            firstFile = false;
            LineMap lm = cu.getLineMap();
            String path = cu.getSourceFile().getName();
            out.append("{\"path\":").append(js(path)).append(",\"types\":[");
            boolean firstType = true;
            for (Tree t : cu.getTypeDecls()) {
                if (t instanceof ClassTree ct) {
                    if (!firstType) out.append(",");
                    firstType = false;
                    emitClass(ct, cu, pos, lm, out);
                }
            }
            out.append("]}");
        }
        out.append("]}");
        fm.close();
        System.out.println(out);
    }

    private static void emitClass(ClassTree ct, CompilationUnitTree cu, SourcePositions pos, LineMap lm, StringBuilder out) {
        long s = pos.getStartPosition(cu, ct);
        long e = pos.getEndPosition(cu, ct);
        out.append("{\"kind\":").append(js(ct.getKind().name()))
           .append(",\"name\":").append(js(ct.getSimpleName().toString()))
           .append(",\"start_byte\":").append(s).append(",\"end_byte\":").append(e)
           .append(",\"start_line\":").append(lineOf(lm, s)).append(",\"end_line\":").append(lineOf(lm, e));

        // Enum constants & fields
        List<String> enumConsts = new ArrayList<>();
        List<VariableTree> fields = new ArrayList<>();
        List<MethodTree> methods = new ArrayList<>();
        for (Tree member : ct.getMembers()) {
            if (member instanceof VariableTree vt) {
                if (ct.getKind() == Tree.Kind.ENUM && vt.getModifiers().getFlags().contains(javax.lang.model.element.Modifier.PUBLIC)
                        && vt.getModifiers().getFlags().contains(javax.lang.model.element.Modifier.STATIC)
                        && vt.getModifiers().getFlags().contains(javax.lang.model.element.Modifier.FINAL)) {
                    enumConsts.add(vt.getName().toString());
                } else {
                    fields.add(vt);
                }
            } else if (member instanceof MethodTree mt) {
                methods.add(mt);
            }
        }
        // Fallback for enum constants parsed before attribution
        if (ct.getKind() == Tree.Kind.ENUM && enumConsts.isEmpty()) {
            for (Tree member : ct.getMembers()) {
                if (member instanceof VariableTree vt && vt.getType() != null
                        && vt.getType().toString().equals(ct.getSimpleName().toString())) {
                    enumConsts.add(vt.getName().toString());
                }
            }
        }

        out.append(",\"enum_constants\":[");
        for (int i = 0; i < enumConsts.size(); i++) {
            if (i > 0) out.append(",");
            out.append(js(enumConsts.get(i)));
        }
        out.append("],\"fields\":[");
        for (int i = 0; i < fields.size(); i++) {
            if (i > 0) out.append(",");
            VariableTree vt = fields.get(i);
            long fs = pos.getStartPosition(cu, vt);
            long fe = pos.getEndPosition(cu, vt);
            out.append("{\"name\":").append(js(vt.getName().toString()))
               .append(",\"type\":").append(js(vt.getType() != null ? vt.getType().toString() : ""))
               .append(",\"start_byte\":").append(fs).append(",\"end_byte\":").append(fe)
               .append(",\"start_line\":").append(lineOf(lm, fs)).append(",\"end_line\":").append(lineOf(lm, fe))
               .append(",\"init\":");
            emitExpr(vt.getInitializer(), cu, pos, lm, out);
            out.append("}");
        }
        out.append("],\"methods\":[");
        for (int i = 0; i < methods.size(); i++) {
            if (i > 0) out.append(",");
            emitMethod(methods.get(i), cu, pos, lm, out);
        }
        out.append("]}");
    }

    private static void emitMethod(MethodTree mt, CompilationUnitTree cu, SourcePositions pos, LineMap lm, StringBuilder out) {
        long s = pos.getStartPosition(cu, mt);
        long e = pos.getEndPosition(cu, mt);
        out.append("{\"name\":").append(js(mt.getName().toString()))
           .append(",\"return_type\":").append(js(mt.getReturnType() != null ? mt.getReturnType().toString() : "<init>"))
           .append(",\"is_private\":").append(mt.getModifiers().getFlags().contains(javax.lang.model.element.Modifier.PRIVATE))
           .append(",\"start_byte\":").append(s).append(",\"end_byte\":").append(e)
           .append(",\"start_line\":").append(lineOf(lm, s)).append(",\"end_line\":").append(lineOf(lm, e))
           .append(",\"params\":[");
        List<? extends VariableTree> params = mt.getParameters();
        for (int i = 0; i < params.size(); i++) {
            if (i > 0) out.append(",");
            VariableTree p = params.get(i);
            out.append("{\"name\":").append(js(p.getName().toString()))
               .append(",\"type\":").append(js(p.getType().toString())).append("}");
        }
        out.append("],\"body\":");
        if (mt.getBody() == null) {
            out.append("null");
        } else {
            emitStmt(mt.getBody(), cu, pos, lm, out);
        }
        out.append("}");
    }

    private static void emitStmt(StatementTree st, CompilationUnitTree cu, SourcePositions pos, LineMap lm, StringBuilder out) {
        if (st == null) {
            out.append("null");
            return;
        }
        long s = pos.getStartPosition(cu, st);
        long e = pos.getEndPosition(cu, st);
        if (st instanceof BlockTree bt) {
            out.append("{\"node\":\"block\",\"start_line\":").append(lineOf(lm, s))
               .append(",\"end_line\":").append(lineOf(lm, e)).append(",\"stmts\":[");
            List<? extends StatementTree> list = bt.getStatements();
            for (int i = 0; i < list.size(); i++) {
                if (i > 0) out.append(",");
                emitStmt(list.get(i), cu, pos, lm, out);
            }
            out.append("]}");
        } else if (st instanceof VariableTree vt) {
            out.append("{\"node\":\"var_decl\",\"name\":").append(js(vt.getName().toString()))
               .append(",\"type\":").append(js(vt.getType().toString()))
               .append(",\"line\":").append(lineOf(lm, s))
               .append(",\"init\":");
            emitExpr(vt.getInitializer(), cu, pos, lm, out);
            out.append("}");
        } else if (st instanceof ExpressionStatementTree est) {
            out.append("{\"node\":\"expr_stmt\",\"line\":").append(lineOf(lm, s)).append(",\"expr\":");
            emitExpr(est.getExpression(), cu, pos, lm, out);
            out.append("}");
        } else if (st instanceof IfTree it) {
            out.append("{\"node\":\"if\",\"line\":").append(lineOf(lm, s)).append(",\"cond\":");
            emitExpr(it.getCondition(), cu, pos, lm, out);
            out.append(",\"then\":");
            emitStmt(it.getThenStatement(), cu, pos, lm, out);
            out.append(",\"else\":");
            emitStmt(it.getElseStatement(), cu, pos, lm, out);
            out.append("}");
        } else if (st instanceof SwitchTree sw) {
            out.append("{\"node\":\"switch\",\"line\":").append(lineOf(lm, s)).append(",\"expr\":");
            emitExpr(sw.getExpression(), cu, pos, lm, out);
            out.append(",\"cases\":[");
            List<? extends CaseTree> cases = sw.getCases();
            for (int i = 0; i < cases.size(); i++) {
                if (i > 0) out.append(",");
                CaseTree ct = cases.get(i);
                out.append("{\"labels\":[");
                List<? extends ExpressionTree> exprs = ct.getExpressions();
                for (int j = 0; j < exprs.size(); j++) {
                    if (j > 0) out.append(",");
                    emitExpr(exprs.get(j), cu, pos, lm, out);
                }
                out.append("],\"stmts\":[");
                List<? extends StatementTree> cstmts = ct.getStatements();
                if (cstmts != null) {
                    for (int j = 0; j < cstmts.size(); j++) {
                        if (j > 0) out.append(",");
                        emitStmt(cstmts.get(j), cu, pos, lm, out);
                    }
                }
                out.append("]}");
            }
            out.append("]}");
        } else if (st instanceof ReturnTree rt) {
            out.append("{\"node\":\"return\",\"line\":").append(lineOf(lm, s)).append(",\"expr\":");
            emitExpr(rt.getExpression(), cu, pos, lm, out);
            out.append("}");
        } else if (st instanceof ThrowTree tt) {
            out.append("{\"node\":\"throw\",\"line\":").append(lineOf(lm, s)).append(",\"expr\":");
            emitExpr(tt.getExpression(), cu, pos, lm, out);
            out.append("}");
        } else if (st instanceof EnhancedForLoopTree ef) {
            out.append("{\"node\":\"enhanced_for\",\"line\":").append(lineOf(lm, s))
               .append(",\"var\":").append(js(ef.getVariable().getName().toString()))
               .append(",\"var_type\":").append(js(ef.getVariable().getType().toString()))
               .append(",\"iterable\":");
            emitExpr(ef.getExpression(), cu, pos, lm, out);
            out.append(",\"body\":");
            emitStmt(ef.getStatement(), cu, pos, lm, out);
            out.append("}");
        } else {
            out.append("{\"node\":\"other_stmt\",\"kind\":").append(js(st.getKind().name()))
               .append(",\"line\":").append(lineOf(lm, s))
               .append(",\"raw\":").append(js(st.toString())).append("}");
        }
    }

    private static void emitExpr(ExpressionTree ex, CompilationUnitTree cu, SourcePositions pos, LineMap lm, StringBuilder out) {
        if (ex == null) {
            out.append("null");
            return;
        }
        if (ex instanceof ParenthesizedTree pt) {
            emitExpr(pt.getExpression(), cu, pos, lm, out);
            return;
        }
        long s = pos.getStartPosition(cu, ex);
        if (ex instanceof IdentifierTree id) {
            out.append("{\"node\":\"ident\",\"name\":").append(js(id.getName().toString())).append("}");
        } else if (ex instanceof LiteralTree lit) {
            out.append("{\"node\":\"literal\",\"kind\":").append(js(lit.getKind().name()))
               .append(",\"value\":").append(lit.getValue() == null ? "null" : js(lit.getValue().toString())).append("}");
        } else if (ex instanceof MemberSelectTree ms) {
            out.append("{\"node\":\"member\",\"member\":").append(js(ms.getIdentifier().toString()))
               .append(",\"target\":");
            emitExpr(ms.getExpression(), cu, pos, lm, out);
            out.append("}");
        } else if (ex instanceof MethodInvocationTree mi) {
            out.append("{\"node\":\"call\",\"line\":").append(lineOf(lm, s)).append(",\"select\":");
            emitExpr(mi.getMethodSelect(), cu, pos, lm, out);
            out.append(",\"args\":[");
            List<? extends ExpressionTree> args = mi.getArguments();
            for (int i = 0; i < args.size(); i++) {
                if (i > 0) out.append(",");
                emitExpr(args.get(i), cu, pos, lm, out);
            }
            out.append("]}");
        } else if (ex instanceof NewClassTree nc) {
            out.append("{\"node\":\"new\",\"class\":").append(js(nc.getIdentifier().toString()))
               .append(",\"line\":").append(lineOf(lm, s)).append(",\"args\":[");
            List<? extends ExpressionTree> args = nc.getArguments();
            for (int i = 0; i < args.size(); i++) {
                if (i > 0) out.append(",");
                emitExpr(args.get(i), cu, pos, lm, out);
            }
            out.append("]}");
        } else if (ex instanceof ConditionalExpressionTree ce) {
            out.append("{\"node\":\"ternary\",\"cond\":");
            emitExpr(ce.getCondition(), cu, pos, lm, out);
            out.append(",\"then\":");
            emitExpr(ce.getTrueExpression(), cu, pos, lm, out);
            out.append(",\"else\":");
            emitExpr(ce.getFalseExpression(), cu, pos, lm, out);
            out.append("}");
        } else if (ex instanceof BinaryTree bt) {
            out.append("{\"node\":\"binary\",\"op\":").append(js(bt.getKind().name())).append(",\"left\":");
            emitExpr(bt.getLeftOperand(), cu, pos, lm, out);
            out.append(",\"right\":");
            emitExpr(bt.getRightOperand(), cu, pos, lm, out);
            out.append("}");
        } else if (ex instanceof UnaryTree ut) {
            out.append("{\"node\":\"unary\",\"op\":").append(js(ut.getKind().name())).append(",\"expr\":");
            emitExpr(ut.getExpression(), cu, pos, lm, out);
            out.append("}");
        } else if (ex instanceof AssignmentTree at) {
            out.append("{\"node\":\"assign\",\"lhs\":");
            emitExpr(at.getVariable(), cu, pos, lm, out);
            out.append(",\"rhs\":");
            emitExpr(at.getExpression(), cu, pos, lm, out);
            out.append("}");
        } else if (ex instanceof MemberReferenceTree mr) {
            out.append("{\"node\":\"method_ref\",\"name\":").append(js(mr.getName().toString()))
               .append(",\"target\":");
            emitExpr(mr.getQualifierExpression(), cu, pos, lm, out);
            out.append("}");
        } else if (ex instanceof SwitchExpressionTree swe) {
            out.append("{\"node\":\"switch_expr\",\"expr\":");
            emitExpr(swe.getExpression(), cu, pos, lm, out);
            out.append(",\"cases\":[");
            List<? extends CaseTree> cases = swe.getCases();
            for (int i = 0; i < cases.size(); i++) {
                if (i > 0) out.append(",");
                CaseTree ct = cases.get(i);
                out.append("{\"labels\":[");
                List<? extends ExpressionTree> exprs = ct.getExpressions();
                for (int j = 0; j < exprs.size(); j++) {
                    if (j > 0) out.append(",");
                    emitExpr(exprs.get(j), cu, pos, lm, out);
                }
                out.append("],\"body\":");
                if (ct.getBody() instanceof ExpressionTree bodyExpr) {
                    emitExpr(bodyExpr, cu, pos, lm, out);
                } else if (ct.getBody() instanceof StatementTree bodyStmt) {
                    emitStmt(bodyStmt, cu, pos, lm, out);
                } else {
                    out.append("null");
                }
                out.append("}");
            }
            out.append("]}");
        } else {
            out.append("{\"node\":\"other_expr\",\"kind\":").append(js(ex.getKind().name()))
               .append(",\"raw\":").append(js(ex.toString())).append("}");
        }
    }

    private static long lineOf(LineMap lm, long pos) {
        return pos >= 0 ? lm.getLineNumber(pos) : -1;
    }

    private static String js(String s) {
        if (s == null) return "null";
        StringBuilder sb = new StringBuilder("\"");
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            switch (c) {
                case '"' -> sb.append("\\\"");
                case '\\' -> sb.append("\\\\");
                case '\n' -> sb.append("\\n");
                case '\r' -> sb.append("\\r");
                case '\t' -> sb.append("\\t");
                default -> {
                    if (c < 0x20) sb.append(String.format("\\u%04x", (int) c));
                    else sb.append(c);
                }
            }
        }
        sb.append("\"");
        return sb.toString();
    }
}
