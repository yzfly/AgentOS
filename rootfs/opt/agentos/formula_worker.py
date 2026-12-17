"""Run only as a short-lived, isolated numerical worker. All data arrives on stdin."""
import ast
import json
import re
import resource
import sys
from decimal import Decimal,DecimalException,ROUND_HALF_UP,localcontext

def compile_formula(source,arity):
    if not isinstance(source,str) or len(source)>180 or not re.fullmatch(r'[a-z0-9*/+(),. <>=!-]+',source):
        raise ValueError
    tree=ast.parse(source,mode='eval')
    allowed=(ast.Expression,ast.Name,ast.Load,ast.Constant,ast.UnaryOp,ast.USub,ast.UAdd,
             ast.BinOp,ast.Add,ast.Sub,ast.Mult,ast.Div,ast.IfExp,ast.Compare,ast.Gt,
             ast.GtE,ast.Lt,ast.LtE,ast.Eq,ast.NotEq,ast.Call)
    nodes=list(ast.walk(tree))
    names=set('xyz'[:arity])
    if len(nodes)>65:raise ValueError
    for n in nodes:
        if not isinstance(n,allowed):raise ValueError
        if isinstance(n,ast.Name) and n.id not in names|{'min','max','abs'}:raise ValueError
        if isinstance(n,ast.Call) and (not isinstance(n.func,ast.Name) or n.func.id not in {'min','max','abs'} or n.keywords):raise ValueError
        if isinstance(n,ast.Constant):
            number=ast.get_source_segment(source,n)
            if not re.fullmatch(r'\d{1,12}(?:\.\d{1,8})?',number):raise ValueError
    if not names.issubset({n.id for n in nodes if isinstance(n,ast.Name)}):raise ValueError
    class Exact(ast.NodeTransformer):
        def visit_Constant(self,node):
            return ast.copy_location(ast.Call(func=ast.Name(id='decimal',ctx=ast.Load()),
                args=[ast.Constant(ast.get_source_segment(source,node))],keywords=[]),node)
    tree=ast.fix_missing_locations(Exact().visit(tree))
    return compile(tree,'<formula>','eval')

def run(candidate,rows,arity,places):
    code=compile_formula(candidate,arity)
    libs={'__builtins__':{},'min':min,'max':max,'abs':abs,'decimal':Decimal}
    unit=Decimal(1).scaleb(-places)
    values=[]
    with localcontext() as context:
        context.prec=42
        context.Emax=80
        context.Emin=-80
        for row in rows:
            value=eval(code,libs,dict(zip('xyz',map(Decimal,row))))
            if type(value)!=Decimal or not value.is_finite() or abs(value)>=10**13:raise ValueError
            values.append(str(value.quantize(unit,rounding=ROUND_HALF_UP)))
    return values

def main():
    for key,limit in ((resource.RLIMIT_AS,110*1024**2),(resource.RLIMIT_CPU,4),
                      (resource.RLIMIT_CORE,0),(resource.RLIMIT_FSIZE,0),(resource.RLIMIT_NOFILE,16)):
        resource.setrlimit(key,(limit,limit))
    job=json.load(sys.stdin)
    result=[]
    for candidate in job['candidates']:
        try:result.append(run(candidate,job['rows'],job['arity'],job['places']))
        except (DecimalException,TypeError,SyntaxError,ValueError,ArithmeticError):result.append(None)
    json.dump(result,sys.stdout,separators=(',',':'))

if __name__=='__main__':main()
