# Generated from grammar/EDL.g4 by ANTLR 4.13.2
from antlr4 import *
if "." in __name__:
    from .EDLParser import EDLParser
else:
    from EDLParser import EDLParser

# This class defines a complete listener for a parse tree produced by EDLParser.
class EDLListener(ParseTreeListener):

    # Enter a parse tree produced by EDLParser#program.
    def enterProgram(self, ctx:EDLParser.ProgramContext):
        pass

    # Exit a parse tree produced by EDLParser#program.
    def exitProgram(self, ctx:EDLParser.ProgramContext):
        pass


    # Enter a parse tree produced by EDLParser#rule_.
    def enterRule_(self, ctx:EDLParser.Rule_Context):
        pass

    # Exit a parse tree produced by EDLParser#rule_.
    def exitRule_(self, ctx:EDLParser.Rule_Context):
        pass


    # Enter a parse tree produced by EDLParser#clause.
    def enterClause(self, ctx:EDLParser.ClauseContext):
        pass

    # Exit a parse tree produced by EDLParser#clause.
    def exitClause(self, ctx:EDLParser.ClauseContext):
        pass


    # Enter a parse tree produced by EDLParser#dispatch.
    def enterDispatch(self, ctx:EDLParser.DispatchContext):
        pass

    # Exit a parse tree produced by EDLParser#dispatch.
    def exitDispatch(self, ctx:EDLParser.DispatchContext):
        pass


    # Enter a parse tree produced by EDLParser#request.
    def enterRequest(self, ctx:EDLParser.RequestContext):
        pass

    # Exit a parse tree produced by EDLParser#request.
    def exitRequest(self, ctx:EDLParser.RequestContext):
        pass


    # Enter a parse tree produced by EDLParser#within.
    def enterWithin(self, ctx:EDLParser.WithinContext):
        pass

    # Exit a parse tree produced by EDLParser#within.
    def exitWithin(self, ctx:EDLParser.WithinContext):
        pass


    # Enter a parse tree produced by EDLParser#route.
    def enterRoute(self, ctx:EDLParser.RouteContext):
        pass

    # Exit a parse tree produced by EDLParser#route.
    def exitRoute(self, ctx:EDLParser.RouteContext):
        pass


    # Enter a parse tree produced by EDLParser#fallback.
    def enterFallback(self, ctx:EDLParser.FallbackContext):
        pass

    # Exit a parse tree produced by EDLParser#fallback.
    def exitFallback(self, ctx:EDLParser.FallbackContext):
        pass


    # Enter a parse tree produced by EDLParser#notify.
    def enterNotify(self, ctx:EDLParser.NotifyContext):
        pass

    # Exit a parse tree produced by EDLParser#notify.
    def exitNotify(self, ctx:EDLParser.NotifyContext):
        pass


    # Enter a parse tree produced by EDLParser#expr.
    def enterExpr(self, ctx:EDLParser.ExprContext):
        pass

    # Exit a parse tree produced by EDLParser#expr.
    def exitExpr(self, ctx:EDLParser.ExprContext):
        pass


    # Enter a parse tree produced by EDLParser#andExpr.
    def enterAndExpr(self, ctx:EDLParser.AndExprContext):
        pass

    # Exit a parse tree produced by EDLParser#andExpr.
    def exitAndExpr(self, ctx:EDLParser.AndExprContext):
        pass


    # Enter a parse tree produced by EDLParser#notExpr.
    def enterNotExpr(self, ctx:EDLParser.NotExprContext):
        pass

    # Exit a parse tree produced by EDLParser#notExpr.
    def exitNotExpr(self, ctx:EDLParser.NotExprContext):
        pass


    # Enter a parse tree produced by EDLParser#comparison.
    def enterComparison(self, ctx:EDLParser.ComparisonContext):
        pass

    # Exit a parse tree produced by EDLParser#comparison.
    def exitComparison(self, ctx:EDLParser.ComparisonContext):
        pass


    # Enter a parse tree produced by EDLParser#operand.
    def enterOperand(self, ctx:EDLParser.OperandContext):
        pass

    # Exit a parse tree produced by EDLParser#operand.
    def exitOperand(self, ctx:EDLParser.OperandContext):
        pass


    # Enter a parse tree produced by EDLParser#field.
    def enterField(self, ctx:EDLParser.FieldContext):
        pass

    # Exit a parse tree produced by EDLParser#field.
    def exitField(self, ctx:EDLParser.FieldContext):
        pass



del EDLParser