# Generated from grammar/EDL.g4 by ANTLR 4.13.2
from antlr4 import *
if "." in __name__:
    from .EDLParser import EDLParser
else:
    from EDLParser import EDLParser

# This class defines a complete generic visitor for a parse tree produced by EDLParser.

class EDLVisitor(ParseTreeVisitor):

    # Visit a parse tree produced by EDLParser#program.
    def visitProgram(self, ctx:EDLParser.ProgramContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#rule_.
    def visitRule_(self, ctx:EDLParser.Rule_Context):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#clause.
    def visitClause(self, ctx:EDLParser.ClauseContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#dispatch.
    def visitDispatch(self, ctx:EDLParser.DispatchContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#request.
    def visitRequest(self, ctx:EDLParser.RequestContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#within.
    def visitWithin(self, ctx:EDLParser.WithinContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#route.
    def visitRoute(self, ctx:EDLParser.RouteContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#fallback.
    def visitFallback(self, ctx:EDLParser.FallbackContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#notify.
    def visitNotify(self, ctx:EDLParser.NotifyContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#expr.
    def visitExpr(self, ctx:EDLParser.ExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#andExpr.
    def visitAndExpr(self, ctx:EDLParser.AndExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#notExpr.
    def visitNotExpr(self, ctx:EDLParser.NotExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#comparison.
    def visitComparison(self, ctx:EDLParser.ComparisonContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#operand.
    def visitOperand(self, ctx:EDLParser.OperandContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by EDLParser#field.
    def visitField(self, ctx:EDLParser.FieldContext):
        return self.visitChildren(ctx)



del EDLParser