"""Exact ordering, independent participation tests, reporting of undefined support."""
def growth(a,b,na,nb):
    if a==b:
        return nb>=na
    if (b>a)!=(nb>na) or nb==na:
        raise ArithmeticError('growth v terminal order')
    return b>a

def gates(a,b,reserve,p5b,p5r,halt_a,halt_b,safe):
    def ratio(k,frac,minimum):
        if a[k] is None or b[k] is None or a[k]<=0:
            return None
        return bool(b[k]>=frac*a[k]) if minimum else bool(b[k]<=frac*a[k])
    return dict(growth=bool(growth(a['growth'],b['growth'],a['end_nav'],b['end_nav'])),
                exposure_all=ratio('risk',.10,False),exposure_active=ratio('active_risk',.10,False),
                total=ratio('deployment',.95,True),matched=ratio('matched',.95,True),
                reserve_history=bool(b['growth']>reserve),reserve_p5=bool(p5b>p5r),
                drawdown=bool(b['drawdown']<=a['drawdown']),halt_paths=bool(halt_b<=halt_a),
                safety=safe)

