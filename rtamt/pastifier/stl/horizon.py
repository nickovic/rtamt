from fractions import Fraction

from rtamt.syntax.ast.visitor.stl.ast_visitor import StlAstVisitor
from rtamt.pastifier.ltl.horizon import LtlHorizon

from rtamt.exception.exception import RTAMTException


def time_bounds(node, ast):
    """Return the bounds of a timed operator in the default unit of the ast.

    As in time_unit_transformer, a begin without unit takes the unit of the end.
    """
    if ast is None:
        return node.begin, node.end

    begin = to_default_unit(node.begin, node.begin_unit or node.end_unit, ast)
    end = to_default_unit(node.end, node.end_unit, ast)
    return begin, end


def to_default_unit(bound, unit, ast):
    # 'default' is the unit of a declared constant that is used without a unit
    if unit in ('', 'default', ast.unit):
        return bound
    return bound * Fraction(ast.U[unit], ast.U[ast.unit])


class StlHorizon(LtlHorizon, StlAstVisitor):

    def __init__(self, ast=None):
        LtlHorizon.__init__(self)
        self.ast = ast

    def visit(self, node, *args, **kwargs):
        return StlAstVisitor.visit(self, node, *args, **kwargs)

    def visitTimedEventually(self, node, *args, **kwargs):
        op_horizon = self.visit(node.children[0], *args, **kwargs)
        begin, end = time_bounds(node, self.ast)
        self.horizons[node] = op_horizon + end
        return op_horizon + end

    def visitTimedAlways(self, node, *args, **kwargs):
        op_horizon = self.visit(node.children[0], *args, **kwargs)
        begin, end = time_bounds(node, self.ast)
        self.horizons[node] = op_horizon + end
        return op_horizon + end

    def visitTimedUntil(self, node, *args, **kwargs):
        op1_horizon = self.visit(node.children[0], *args, **kwargs)
        op2_horizon = self.visit(node.children[1], *args, **kwargs)
        begin, end = time_bounds(node, self.ast)
        out = max(op1_horizon, op2_horizon) + end
        self.horizons[node] = out
        return out

    def visitTimedOnce(self, node, *args, **kwargs):
        op_horizon = self.visit(node.children[0], *args, **kwargs)
        self.horizons[node] = op_horizon
        return op_horizon

    def visitTimedHistorically(self, node, *args, **kwargs):
        op_horizon = self.visit(node.children[0], *args, **kwargs)
        self.horizons[node] = op_horizon
        return op_horizon

    def visitTimedSince(self, node, *args, **kwargs):
        op1_horizon = self.visit(node.children[0], *args, **kwargs)
        op2_horizon = self.visit(node.children[1], *args, **kwargs)
        out = max(op1_horizon, op2_horizon)
        self.horizons[node] = out
        return out

    def visitTimedPrecedes(self, node, *args, **kwargs):
        op1_horizon = self.visit(node.children[0], *args, **kwargs)
        op2_horizon = self.visit(node.children[1], *args, **kwargs)
        out = max(op1_horizon, op2_horizon)
        self.horizons[node] = out
        return out

    def visitDefault(self, node):
        raise RTAMTException('STL Pastifier: encountered unexpected type of node.')
