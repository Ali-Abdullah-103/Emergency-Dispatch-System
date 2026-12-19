# Generated from grammar/EDL.g4 by ANTLR 4.13.2
# encoding: utf-8
from antlr4 import *
from io import StringIO
import sys
if sys.version_info[1] > 5:
	from typing import TextIO
else:
	from typing.io import TextIO

def serializedATN():
    return [
        4,1,32,145,2,0,7,0,2,1,7,1,2,2,7,2,2,3,7,3,2,4,7,4,2,5,7,5,2,6,7,
        6,2,7,7,7,2,8,7,8,2,9,7,9,2,10,7,10,2,11,7,11,2,12,7,12,2,13,7,13,
        2,14,7,14,1,0,5,0,32,8,0,10,0,12,0,35,9,0,1,0,1,0,1,1,1,1,1,1,1,
        1,3,1,43,8,1,1,1,1,1,1,1,1,1,5,1,49,8,1,10,1,12,1,52,9,1,1,1,1,1,
        1,2,1,2,1,2,1,2,1,2,3,2,61,8,2,1,3,1,3,1,3,1,3,5,3,67,8,3,10,3,12,
        3,70,9,3,1,4,1,4,1,4,1,4,3,4,76,8,4,1,5,1,5,1,5,1,5,1,6,1,6,1,6,
        1,6,1,6,1,6,3,6,88,8,6,1,7,1,7,1,7,1,7,1,7,1,8,1,8,1,8,1,9,1,9,1,
        9,5,9,101,8,9,10,9,12,9,104,9,9,1,10,1,10,1,10,5,10,109,8,10,10,
        10,12,10,112,9,10,1,11,1,11,1,11,3,11,117,8,11,1,12,1,12,1,12,1,
        12,1,12,3,12,124,8,12,1,13,1,13,1,13,1,13,1,13,1,13,1,13,1,13,1,
        13,3,13,135,8,13,1,14,1,14,1,14,5,14,140,8,14,10,14,12,14,143,9,
        14,1,14,0,0,15,0,2,4,6,8,10,12,14,16,18,20,22,24,26,28,0,0,150,0,
        33,1,0,0,0,2,38,1,0,0,0,4,60,1,0,0,0,6,62,1,0,0,0,8,71,1,0,0,0,10,
        77,1,0,0,0,12,81,1,0,0,0,14,89,1,0,0,0,16,94,1,0,0,0,18,97,1,0,0,
        0,20,105,1,0,0,0,22,116,1,0,0,0,24,118,1,0,0,0,26,134,1,0,0,0,28,
        136,1,0,0,0,30,32,3,2,1,0,31,30,1,0,0,0,32,35,1,0,0,0,33,31,1,0,
        0,0,33,34,1,0,0,0,34,36,1,0,0,0,35,33,1,0,0,0,36,37,5,0,0,1,37,1,
        1,0,0,0,38,39,5,6,0,0,39,42,5,28,0,0,40,41,5,7,0,0,41,43,5,29,0,
        0,42,40,1,0,0,0,42,43,1,0,0,0,43,44,1,0,0,0,44,45,5,1,0,0,45,46,
        5,8,0,0,46,50,3,18,9,0,47,49,3,4,2,0,48,47,1,0,0,0,49,52,1,0,0,0,
        50,48,1,0,0,0,50,51,1,0,0,0,51,53,1,0,0,0,52,50,1,0,0,0,53,54,5,
        17,0,0,54,3,1,0,0,0,55,61,3,6,3,0,56,61,3,10,5,0,57,61,3,12,6,0,
        58,61,3,14,7,0,59,61,3,16,8,0,60,55,1,0,0,0,60,56,1,0,0,0,60,57,
        1,0,0,0,60,58,1,0,0,0,60,59,1,0,0,0,61,5,1,0,0,0,62,63,5,9,0,0,63,
        68,3,8,4,0,64,65,5,2,0,0,65,67,3,8,4,0,66,64,1,0,0,0,67,70,1,0,0,
        0,68,66,1,0,0,0,68,69,1,0,0,0,69,7,1,0,0,0,70,68,1,0,0,0,71,72,5,
        29,0,0,72,75,5,28,0,0,73,74,5,10,0,0,74,76,5,30,0,0,75,73,1,0,0,
        0,75,76,1,0,0,0,76,9,1,0,0,0,77,78,5,11,0,0,78,79,5,29,0,0,79,80,
        5,24,0,0,80,11,1,0,0,0,81,82,5,12,0,0,82,83,5,13,0,0,83,87,5,25,
        0,0,84,85,5,10,0,0,85,86,5,26,0,0,86,88,5,30,0,0,87,84,1,0,0,0,87,
        88,1,0,0,0,88,13,1,0,0,0,89,90,5,14,0,0,90,91,5,15,0,0,91,92,5,29,
        0,0,92,93,5,24,0,0,93,15,1,0,0,0,94,95,5,16,0,0,95,96,5,30,0,0,96,
        17,1,0,0,0,97,102,3,20,10,0,98,99,5,19,0,0,99,101,3,20,10,0,100,
        98,1,0,0,0,101,104,1,0,0,0,102,100,1,0,0,0,102,103,1,0,0,0,103,19,
        1,0,0,0,104,102,1,0,0,0,105,110,3,22,11,0,106,107,5,18,0,0,107,109,
        3,22,11,0,108,106,1,0,0,0,109,112,1,0,0,0,110,108,1,0,0,0,110,111,
        1,0,0,0,111,21,1,0,0,0,112,110,1,0,0,0,113,114,5,20,0,0,114,117,
        3,22,11,0,115,117,3,24,12,0,116,113,1,0,0,0,116,115,1,0,0,0,117,
        23,1,0,0,0,118,123,3,26,13,0,119,120,5,27,0,0,120,124,3,26,13,0,
        121,122,5,21,0,0,122,124,5,30,0,0,123,119,1,0,0,0,123,121,1,0,0,
        0,123,124,1,0,0,0,124,25,1,0,0,0,125,135,3,28,14,0,126,135,5,29,
        0,0,127,135,5,30,0,0,128,135,5,22,0,0,129,135,5,23,0,0,130,131,5,
        3,0,0,131,132,3,18,9,0,132,133,5,4,0,0,133,135,1,0,0,0,134,125,1,
        0,0,0,134,126,1,0,0,0,134,127,1,0,0,0,134,128,1,0,0,0,134,129,1,
        0,0,0,134,130,1,0,0,0,135,27,1,0,0,0,136,141,5,28,0,0,137,138,5,
        5,0,0,138,140,5,28,0,0,139,137,1,0,0,0,140,143,1,0,0,0,141,139,1,
        0,0,0,141,142,1,0,0,0,142,29,1,0,0,0,143,141,1,0,0,0,13,33,42,50,
        60,68,75,87,102,110,116,123,134,141
    ]

class EDLParser ( Parser ):

    grammarFileName = "EDL.g4"

    atn = ATNDeserializer().deserialize(serializedATN())

    decisionsToDFA = [ DFA(ds, i) for i, ds in enumerate(atn.decisionToState) ]

    sharedContextCache = PredictionContextCache()

    literalNames = [ "<INVALID>", "':'", "','", "'('", "')'", "'.'", "'RULE'", 
                     "'PRIORITY'", "'WHEN'", "'DISPATCH'", "'WITH'", "'WITHIN'", 
                     "'ROUTE'", "'TO'", "'FALLBACK'", "'RADIUS'", "'NOTIFY'", 
                     "'END'", "'AND'", "'OR'", "'NOT'", "'MATCHES'", "'true'", 
                     "'false'", "'km'", "'hospital'", "'unit'" ]

    symbolicNames = [ "<INVALID>", "<INVALID>", "<INVALID>", "<INVALID>", 
                      "<INVALID>", "<INVALID>", "RULE", "PRIORITY", "WHEN", 
                      "DISPATCH", "WITH", "WITHIN", "ROUTE", "TO", "FALLBACK", 
                      "RADIUS", "NOTIFY", "END", "AND", "OR", "NOT", "MATCHES", 
                      "TRUE", "FALSE", "KM", "HOSPITAL", "UNIT", "COMPARE_OP", 
                      "IDENT", "NUMBER", "STRING", "COMMENT", "WS" ]

    RULE_program = 0
    RULE_rule_ = 1
    RULE_clause = 2
    RULE_dispatch = 3
    RULE_request = 4
    RULE_within = 5
    RULE_route = 6
    RULE_fallback = 7
    RULE_notify = 8
    RULE_expr = 9
    RULE_andExpr = 10
    RULE_notExpr = 11
    RULE_comparison = 12
    RULE_operand = 13
    RULE_field = 14

    ruleNames =  [ "program", "rule_", "clause", "dispatch", "request", 
                   "within", "route", "fallback", "notify", "expr", "andExpr", 
                   "notExpr", "comparison", "operand", "field" ]

    EOF = Token.EOF
    T__0=1
    T__1=2
    T__2=3
    T__3=4
    T__4=5
    RULE=6
    PRIORITY=7
    WHEN=8
    DISPATCH=9
    WITH=10
    WITHIN=11
    ROUTE=12
    TO=13
    FALLBACK=14
    RADIUS=15
    NOTIFY=16
    END=17
    AND=18
    OR=19
    NOT=20
    MATCHES=21
    TRUE=22
    FALSE=23
    KM=24
    HOSPITAL=25
    UNIT=26
    COMPARE_OP=27
    IDENT=28
    NUMBER=29
    STRING=30
    COMMENT=31
    WS=32

    def __init__(self, input:TokenStream, output:TextIO = sys.stdout):
        super().__init__(input, output)
        self.checkVersion("4.13.2")
        self._interp = ParserATNSimulator(self, self.atn, self.decisionsToDFA, self.sharedContextCache)
        self._predicates = None




    class ProgramContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def EOF(self):
            return self.getToken(EDLParser.EOF, 0)

        def rule_(self, i:int=None):
            if i is None:
                return self.getTypedRuleContexts(EDLParser.Rule_Context)
            else:
                return self.getTypedRuleContext(EDLParser.Rule_Context,i)


        def getRuleIndex(self):
            return EDLParser.RULE_program

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterProgram" ):
                listener.enterProgram(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitProgram" ):
                listener.exitProgram(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitProgram" ):
                return visitor.visitProgram(self)
            else:
                return visitor.visitChildren(self)




    def program(self):

        localctx = EDLParser.ProgramContext(self, self._ctx, self.state)
        self.enterRule(localctx, 0, self.RULE_program)
        self._la = 0 # Token type
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 33
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            while _la==6:
                self.state = 30
                self.rule_()
                self.state = 35
                self._errHandler.sync(self)
                _la = self._input.LA(1)

            self.state = 36
            self.match(EDLParser.EOF)
        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class Rule_Context(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def RULE(self):
            return self.getToken(EDLParser.RULE, 0)

        def IDENT(self):
            return self.getToken(EDLParser.IDENT, 0)

        def WHEN(self):
            return self.getToken(EDLParser.WHEN, 0)

        def expr(self):
            return self.getTypedRuleContext(EDLParser.ExprContext,0)


        def END(self):
            return self.getToken(EDLParser.END, 0)

        def PRIORITY(self):
            return self.getToken(EDLParser.PRIORITY, 0)

        def NUMBER(self):
            return self.getToken(EDLParser.NUMBER, 0)

        def clause(self, i:int=None):
            if i is None:
                return self.getTypedRuleContexts(EDLParser.ClauseContext)
            else:
                return self.getTypedRuleContext(EDLParser.ClauseContext,i)


        def getRuleIndex(self):
            return EDLParser.RULE_rule_

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterRule_" ):
                listener.enterRule_(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitRule_" ):
                listener.exitRule_(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitRule_" ):
                return visitor.visitRule_(self)
            else:
                return visitor.visitChildren(self)




    def rule_(self):

        localctx = EDLParser.Rule_Context(self, self._ctx, self.state)
        self.enterRule(localctx, 2, self.RULE_rule_)
        self._la = 0 # Token type
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 38
            self.match(EDLParser.RULE)
            self.state = 39
            self.match(EDLParser.IDENT)
            self.state = 42
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            if _la==7:
                self.state = 40
                self.match(EDLParser.PRIORITY)
                self.state = 41
                self.match(EDLParser.NUMBER)


            self.state = 44
            self.match(EDLParser.T__0)
            self.state = 45
            self.match(EDLParser.WHEN)
            self.state = 46
            self.expr()
            self.state = 50
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            while (((_la) & ~0x3f) == 0 and ((1 << _la) & 88576) != 0):
                self.state = 47
                self.clause()
                self.state = 52
                self._errHandler.sync(self)
                _la = self._input.LA(1)

            self.state = 53
            self.match(EDLParser.END)
        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class ClauseContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def dispatch(self):
            return self.getTypedRuleContext(EDLParser.DispatchContext,0)


        def within(self):
            return self.getTypedRuleContext(EDLParser.WithinContext,0)


        def route(self):
            return self.getTypedRuleContext(EDLParser.RouteContext,0)


        def fallback(self):
            return self.getTypedRuleContext(EDLParser.FallbackContext,0)


        def notify(self):
            return self.getTypedRuleContext(EDLParser.NotifyContext,0)


        def getRuleIndex(self):
            return EDLParser.RULE_clause

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterClause" ):
                listener.enterClause(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitClause" ):
                listener.exitClause(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitClause" ):
                return visitor.visitClause(self)
            else:
                return visitor.visitChildren(self)




    def clause(self):

        localctx = EDLParser.ClauseContext(self, self._ctx, self.state)
        self.enterRule(localctx, 4, self.RULE_clause)
        try:
            self.state = 60
            self._errHandler.sync(self)
            token = self._input.LA(1)
            if token in [9]:
                self.enterOuterAlt(localctx, 1)
                self.state = 55
                self.dispatch()
                pass
            elif token in [11]:
                self.enterOuterAlt(localctx, 2)
                self.state = 56
                self.within()
                pass
            elif token in [12]:
                self.enterOuterAlt(localctx, 3)
                self.state = 57
                self.route()
                pass
            elif token in [14]:
                self.enterOuterAlt(localctx, 4)
                self.state = 58
                self.fallback()
                pass
            elif token in [16]:
                self.enterOuterAlt(localctx, 5)
                self.state = 59
                self.notify()
                pass
            else:
                raise NoViableAltException(self)

        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class DispatchContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def DISPATCH(self):
            return self.getToken(EDLParser.DISPATCH, 0)

        def request(self, i:int=None):
            if i is None:
                return self.getTypedRuleContexts(EDLParser.RequestContext)
            else:
                return self.getTypedRuleContext(EDLParser.RequestContext,i)


        def getRuleIndex(self):
            return EDLParser.RULE_dispatch

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterDispatch" ):
                listener.enterDispatch(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitDispatch" ):
                listener.exitDispatch(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitDispatch" ):
                return visitor.visitDispatch(self)
            else:
                return visitor.visitChildren(self)




    def dispatch(self):

        localctx = EDLParser.DispatchContext(self, self._ctx, self.state)
        self.enterRule(localctx, 6, self.RULE_dispatch)
        self._la = 0 # Token type
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 62
            self.match(EDLParser.DISPATCH)
            self.state = 63
            self.request()
            self.state = 68
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            while _la==2:
                self.state = 64
                self.match(EDLParser.T__1)
                self.state = 65
                self.request()
                self.state = 70
                self._errHandler.sync(self)
                _la = self._input.LA(1)

        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class RequestContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def NUMBER(self):
            return self.getToken(EDLParser.NUMBER, 0)

        def IDENT(self):
            return self.getToken(EDLParser.IDENT, 0)

        def WITH(self):
            return self.getToken(EDLParser.WITH, 0)

        def STRING(self):
            return self.getToken(EDLParser.STRING, 0)

        def getRuleIndex(self):
            return EDLParser.RULE_request

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterRequest" ):
                listener.enterRequest(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitRequest" ):
                listener.exitRequest(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitRequest" ):
                return visitor.visitRequest(self)
            else:
                return visitor.visitChildren(self)




    def request(self):

        localctx = EDLParser.RequestContext(self, self._ctx, self.state)
        self.enterRule(localctx, 8, self.RULE_request)
        self._la = 0 # Token type
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 71
            self.match(EDLParser.NUMBER)
            self.state = 72
            self.match(EDLParser.IDENT)
            self.state = 75
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            if _la==10:
                self.state = 73
                self.match(EDLParser.WITH)
                self.state = 74
                self.match(EDLParser.STRING)


        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class WithinContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def WITHIN(self):
            return self.getToken(EDLParser.WITHIN, 0)

        def NUMBER(self):
            return self.getToken(EDLParser.NUMBER, 0)

        def KM(self):
            return self.getToken(EDLParser.KM, 0)

        def getRuleIndex(self):
            return EDLParser.RULE_within

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterWithin" ):
                listener.enterWithin(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitWithin" ):
                listener.exitWithin(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitWithin" ):
                return visitor.visitWithin(self)
            else:
                return visitor.visitChildren(self)




    def within(self):

        localctx = EDLParser.WithinContext(self, self._ctx, self.state)
        self.enterRule(localctx, 10, self.RULE_within)
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 77
            self.match(EDLParser.WITHIN)
            self.state = 78
            self.match(EDLParser.NUMBER)
            self.state = 79
            self.match(EDLParser.KM)
        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class RouteContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def ROUTE(self):
            return self.getToken(EDLParser.ROUTE, 0)

        def TO(self):
            return self.getToken(EDLParser.TO, 0)

        def HOSPITAL(self):
            return self.getToken(EDLParser.HOSPITAL, 0)

        def WITH(self):
            return self.getToken(EDLParser.WITH, 0)

        def UNIT(self):
            return self.getToken(EDLParser.UNIT, 0)

        def STRING(self):
            return self.getToken(EDLParser.STRING, 0)

        def getRuleIndex(self):
            return EDLParser.RULE_route

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterRoute" ):
                listener.enterRoute(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitRoute" ):
                listener.exitRoute(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitRoute" ):
                return visitor.visitRoute(self)
            else:
                return visitor.visitChildren(self)




    def route(self):

        localctx = EDLParser.RouteContext(self, self._ctx, self.state)
        self.enterRule(localctx, 12, self.RULE_route)
        self._la = 0 # Token type
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 81
            self.match(EDLParser.ROUTE)
            self.state = 82
            self.match(EDLParser.TO)
            self.state = 83
            self.match(EDLParser.HOSPITAL)
            self.state = 87
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            if _la==10:
                self.state = 84
                self.match(EDLParser.WITH)
                self.state = 85
                self.match(EDLParser.UNIT)
                self.state = 86
                self.match(EDLParser.STRING)


        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class FallbackContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def FALLBACK(self):
            return self.getToken(EDLParser.FALLBACK, 0)

        def RADIUS(self):
            return self.getToken(EDLParser.RADIUS, 0)

        def NUMBER(self):
            return self.getToken(EDLParser.NUMBER, 0)

        def KM(self):
            return self.getToken(EDLParser.KM, 0)

        def getRuleIndex(self):
            return EDLParser.RULE_fallback

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterFallback" ):
                listener.enterFallback(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitFallback" ):
                listener.exitFallback(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitFallback" ):
                return visitor.visitFallback(self)
            else:
                return visitor.visitChildren(self)




    def fallback(self):

        localctx = EDLParser.FallbackContext(self, self._ctx, self.state)
        self.enterRule(localctx, 14, self.RULE_fallback)
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 89
            self.match(EDLParser.FALLBACK)
            self.state = 90
            self.match(EDLParser.RADIUS)
            self.state = 91
            self.match(EDLParser.NUMBER)
            self.state = 92
            self.match(EDLParser.KM)
        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class NotifyContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def NOTIFY(self):
            return self.getToken(EDLParser.NOTIFY, 0)

        def STRING(self):
            return self.getToken(EDLParser.STRING, 0)

        def getRuleIndex(self):
            return EDLParser.RULE_notify

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterNotify" ):
                listener.enterNotify(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitNotify" ):
                listener.exitNotify(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitNotify" ):
                return visitor.visitNotify(self)
            else:
                return visitor.visitChildren(self)




    def notify(self):

        localctx = EDLParser.NotifyContext(self, self._ctx, self.state)
        self.enterRule(localctx, 16, self.RULE_notify)
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 94
            self.match(EDLParser.NOTIFY)
            self.state = 95
            self.match(EDLParser.STRING)
        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class ExprContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def andExpr(self, i:int=None):
            if i is None:
                return self.getTypedRuleContexts(EDLParser.AndExprContext)
            else:
                return self.getTypedRuleContext(EDLParser.AndExprContext,i)


        def OR(self, i:int=None):
            if i is None:
                return self.getTokens(EDLParser.OR)
            else:
                return self.getToken(EDLParser.OR, i)

        def getRuleIndex(self):
            return EDLParser.RULE_expr

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterExpr" ):
                listener.enterExpr(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitExpr" ):
                listener.exitExpr(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitExpr" ):
                return visitor.visitExpr(self)
            else:
                return visitor.visitChildren(self)




    def expr(self):

        localctx = EDLParser.ExprContext(self, self._ctx, self.state)
        self.enterRule(localctx, 18, self.RULE_expr)
        self._la = 0 # Token type
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 97
            self.andExpr()
            self.state = 102
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            while _la==19:
                self.state = 98
                self.match(EDLParser.OR)
                self.state = 99
                self.andExpr()
                self.state = 104
                self._errHandler.sync(self)
                _la = self._input.LA(1)

        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class AndExprContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def notExpr(self, i:int=None):
            if i is None:
                return self.getTypedRuleContexts(EDLParser.NotExprContext)
            else:
                return self.getTypedRuleContext(EDLParser.NotExprContext,i)


        def AND(self, i:int=None):
            if i is None:
                return self.getTokens(EDLParser.AND)
            else:
                return self.getToken(EDLParser.AND, i)

        def getRuleIndex(self):
            return EDLParser.RULE_andExpr

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterAndExpr" ):
                listener.enterAndExpr(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitAndExpr" ):
                listener.exitAndExpr(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitAndExpr" ):
                return visitor.visitAndExpr(self)
            else:
                return visitor.visitChildren(self)




    def andExpr(self):

        localctx = EDLParser.AndExprContext(self, self._ctx, self.state)
        self.enterRule(localctx, 20, self.RULE_andExpr)
        self._la = 0 # Token type
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 105
            self.notExpr()
            self.state = 110
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            while _la==18:
                self.state = 106
                self.match(EDLParser.AND)
                self.state = 107
                self.notExpr()
                self.state = 112
                self._errHandler.sync(self)
                _la = self._input.LA(1)

        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class NotExprContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def NOT(self):
            return self.getToken(EDLParser.NOT, 0)

        def notExpr(self):
            return self.getTypedRuleContext(EDLParser.NotExprContext,0)


        def comparison(self):
            return self.getTypedRuleContext(EDLParser.ComparisonContext,0)


        def getRuleIndex(self):
            return EDLParser.RULE_notExpr

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterNotExpr" ):
                listener.enterNotExpr(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitNotExpr" ):
                listener.exitNotExpr(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitNotExpr" ):
                return visitor.visitNotExpr(self)
            else:
                return visitor.visitChildren(self)




    def notExpr(self):

        localctx = EDLParser.NotExprContext(self, self._ctx, self.state)
        self.enterRule(localctx, 22, self.RULE_notExpr)
        try:
            self.state = 116
            self._errHandler.sync(self)
            token = self._input.LA(1)
            if token in [20]:
                self.enterOuterAlt(localctx, 1)
                self.state = 113
                self.match(EDLParser.NOT)
                self.state = 114
                self.notExpr()
                pass
            elif token in [3, 22, 23, 28, 29, 30]:
                self.enterOuterAlt(localctx, 2)
                self.state = 115
                self.comparison()
                pass
            else:
                raise NoViableAltException(self)

        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class ComparisonContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def operand(self, i:int=None):
            if i is None:
                return self.getTypedRuleContexts(EDLParser.OperandContext)
            else:
                return self.getTypedRuleContext(EDLParser.OperandContext,i)


        def COMPARE_OP(self):
            return self.getToken(EDLParser.COMPARE_OP, 0)

        def MATCHES(self):
            return self.getToken(EDLParser.MATCHES, 0)

        def STRING(self):
            return self.getToken(EDLParser.STRING, 0)

        def getRuleIndex(self):
            return EDLParser.RULE_comparison

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterComparison" ):
                listener.enterComparison(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitComparison" ):
                listener.exitComparison(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitComparison" ):
                return visitor.visitComparison(self)
            else:
                return visitor.visitChildren(self)




    def comparison(self):

        localctx = EDLParser.ComparisonContext(self, self._ctx, self.state)
        self.enterRule(localctx, 24, self.RULE_comparison)
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 118
            self.operand()
            self.state = 123
            self._errHandler.sync(self)
            token = self._input.LA(1)
            if token in [27]:
                self.state = 119
                self.match(EDLParser.COMPARE_OP)
                self.state = 120
                self.operand()
                pass
            elif token in [21]:
                self.state = 121
                self.match(EDLParser.MATCHES)
                self.state = 122
                self.match(EDLParser.STRING)
                pass
            elif token in [4, 9, 11, 12, 14, 16, 17, 18, 19]:
                pass
            else:
                pass
        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class OperandContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def field(self):
            return self.getTypedRuleContext(EDLParser.FieldContext,0)


        def NUMBER(self):
            return self.getToken(EDLParser.NUMBER, 0)

        def STRING(self):
            return self.getToken(EDLParser.STRING, 0)

        def TRUE(self):
            return self.getToken(EDLParser.TRUE, 0)

        def FALSE(self):
            return self.getToken(EDLParser.FALSE, 0)

        def expr(self):
            return self.getTypedRuleContext(EDLParser.ExprContext,0)


        def getRuleIndex(self):
            return EDLParser.RULE_operand

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterOperand" ):
                listener.enterOperand(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitOperand" ):
                listener.exitOperand(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitOperand" ):
                return visitor.visitOperand(self)
            else:
                return visitor.visitChildren(self)




    def operand(self):

        localctx = EDLParser.OperandContext(self, self._ctx, self.state)
        self.enterRule(localctx, 26, self.RULE_operand)
        try:
            self.state = 134
            self._errHandler.sync(self)
            token = self._input.LA(1)
            if token in [28]:
                self.enterOuterAlt(localctx, 1)
                self.state = 125
                self.field()
                pass
            elif token in [29]:
                self.enterOuterAlt(localctx, 2)
                self.state = 126
                self.match(EDLParser.NUMBER)
                pass
            elif token in [30]:
                self.enterOuterAlt(localctx, 3)
                self.state = 127
                self.match(EDLParser.STRING)
                pass
            elif token in [22]:
                self.enterOuterAlt(localctx, 4)
                self.state = 128
                self.match(EDLParser.TRUE)
                pass
            elif token in [23]:
                self.enterOuterAlt(localctx, 5)
                self.state = 129
                self.match(EDLParser.FALSE)
                pass
            elif token in [3]:
                self.enterOuterAlt(localctx, 6)
                self.state = 130
                self.match(EDLParser.T__2)
                self.state = 131
                self.expr()
                self.state = 132
                self.match(EDLParser.T__3)
                pass
            else:
                raise NoViableAltException(self)

        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx


    class FieldContext(ParserRuleContext):
        __slots__ = 'parser'

        def __init__(self, parser, parent:ParserRuleContext=None, invokingState:int=-1):
            super().__init__(parent, invokingState)
            self.parser = parser

        def IDENT(self, i:int=None):
            if i is None:
                return self.getTokens(EDLParser.IDENT)
            else:
                return self.getToken(EDLParser.IDENT, i)

        def getRuleIndex(self):
            return EDLParser.RULE_field

        def enterRule(self, listener:ParseTreeListener):
            if hasattr( listener, "enterField" ):
                listener.enterField(self)

        def exitRule(self, listener:ParseTreeListener):
            if hasattr( listener, "exitField" ):
                listener.exitField(self)

        def accept(self, visitor:ParseTreeVisitor):
            if hasattr( visitor, "visitField" ):
                return visitor.visitField(self)
            else:
                return visitor.visitChildren(self)




    def field(self):

        localctx = EDLParser.FieldContext(self, self._ctx, self.state)
        self.enterRule(localctx, 28, self.RULE_field)
        self._la = 0 # Token type
        try:
            self.enterOuterAlt(localctx, 1)
            self.state = 136
            self.match(EDLParser.IDENT)
            self.state = 141
            self._errHandler.sync(self)
            _la = self._input.LA(1)
            while _la==5:
                self.state = 137
                self.match(EDLParser.T__4)
                self.state = 138
                self.match(EDLParser.IDENT)
                self.state = 143
                self._errHandler.sync(self)
                _la = self._input.LA(1)

        except RecognitionException as re:
            localctx.exception = re
            self._errHandler.reportError(self, re)
            self._errHandler.recover(self, re)
        finally:
            self.exitRule()
        return localctx





