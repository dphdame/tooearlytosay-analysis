#!/usr/bin/env python3
"""Retained numerical audit, not empirical evidence or calibrated research inference.

No time limit. Rules, seeds, starts and scenarios depend on numerical change only,
never on distance to planted parameters. All local, failed and boundary fits stay.
Worker count changes scheduling only; ordered tasks and reductions are fixed.
Gamma_hat denotes Gamma0 and sigma_gamma_hat denotes independent sigma_u,
retaining the base harness parameter names for same-panel Q13 comparisons.
Recorded score vectors are optimizer gradients of negative mean log likelihood;
projected scores apply optimizer-bound conditions.
"""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from scipy.optimize import minimize
from scipy.special import ndtri
from scipy.stats import beta, chi2, qmc
import verify_scale_complementarity as base

ROOT=Path(__file__).resolve().parents[1]
SCHEMA='encompassing_robustness_v1'
LADDER=[13,21,31,41,61,81]
POI=['kappa_hat','rho_hat','Gamma_hat','sigma_gamma_hat']
CHANGE_TOL=.01
STARTS=[np.r_[0.,0.,np.log([2.,2.]),np.arctanh(.2),-1.,0.,1.],
        np.r_[.3,-.3,np.log([3.,2.]),np.arctanh(.7),-3.,.5,2.],
        np.r_[-.3,.3,np.log([2.,3.]),np.arctanh(-.2),0.,-.5,3.]]
START_NAMES=['neutral','dispersed','negative_slope']
BOUNDS=[(-3,3)]*2+[(-.7,1.8)]*2+[(-2.3,2.3),(-10,5),(-2,3),(0,6)]
RULE=dict(ladder=LADDER,absolute_parameter_tolerance=CHANGE_TOL,parameters=POI,
    references=['original_reference','amended_reference','amended_replication_1'],
    rule='Smallest Q with a next rung for which best-objective parameters change <0.01 at that next rung AND the range across ALL three starts is <0.01 at BOTH rungs, in both models on every reference panel. All fits must be accepted stationary. No comparison to truth. Best objective is selected regardless of truth or boundary.',
    unresolved_policy='No interpretive Q if no rung qualifies. Run the complete 30 power and 30 null panels at the highest ladder Q=81 as an unresolved numerical audit, without recovery claims.',
    objective_mode_tolerance_total_loglik=.01,
    local_mode_rule='A start more than 0.01 total log likelihood below the best is a suboptimal local outcome; distinct objectives separated by >0.01 count as objective modes. This is a diagnostic, not proof of all modes.',
    profile_sigma_u_grid=[0.,.25,.5,.75,1.,1.5,2.,3.,4.,6.],
    optimizer=dict(ftol=2e-10,gtol=1e-5,maxiter=400,maxls=40),
    starts={name:x.tolist() for name,x in zip(START_NAMES,STARTS)})


def objective_factory(y,q,scale):
    """Same likelihood/scores as base; stream node blocks to bound memory at Q81.

    With shared period intercept shifts, choice histories' A/B/AB counts are
    sufficient for the picked-utility part of every score. Integrate likelihood
    and its derivatives together, then divide by the integrated likelihood.
    """
    z,w=base.panel_nodes(q,True);hist,counts,_=base.panel_histories(y)
    composition=np.stack([(hist==1).sum(1),(hist==2).sum(1),(hist==3).sum(1)],axis=1)
    classes,first,inverse=np.unique(composition,axis=0,return_index=True,return_inverse=True)
    h=hist[first];c=np.bincount(inverse,weights=counts)
    chosen_delta=(((hist==1)|(hist==3))*base.DA+((hist==2)|(hist==3))*base.DB).sum(1)
    constant=float(counts@(chosen_delta-chosen_delta[first][inverse]));n=counts.sum()
    ca=classes[:,0]+classes[:,2];cb=classes[:,1]+classes[:,2];cab=classes[:,2]
    size=8 if scale else 7
    def objective(x):
        li=np.zeros(len(h));dli=np.zeros((len(h),size))
        for offset in range(0,len(z),8192):
            zz=z[offset:offset+8192];ww=w[offset:offset+8192]
            p,(ta,tb,bar)=base.panel_probabilities(x,zz,ind=True,scale=scale)
            joint=np.ones((len(zz),len(h)))
            for t in range(6):joint*=p[:,t,h[:,t]]
            joint*=ww[:,None]
            pa=(p[:,:,1]+p[:,:,3]).sum(axis=1);pb=(p[:,:,2]+p[:,:,3]).sum(axis=1);pab=p[:,:,3].sum(axis=1)
            _,sa,sb,r,g,k,sg=base.unpack(x,ind=True,scale=scale)
            dr=sb*((1-r*r)*zz[:,0]-r*np.sqrt(1-r*r)*zz[:,1])
            moments=joint.T@np.c_[np.ones(len(zz)),ta,tb,dr,bar,zz[:,2],pa,pb,pab,
                ta*(pa+k*pab/2),tb*(pb+k*pab/2),dr*(pb+k*pab/2),bar*pab,zz[:,2]*pab]
            block=np.empty((len(h),size))
            block[:,0]=moments[:,0]*ca-moments[:,6]
            block[:,1]=moments[:,0]*cb-moments[:,7]
            block[:,2]=moments[:,1]*(ca+k*cab/2)-moments[:,9]
            block[:,3]=moments[:,2]*(cb+k*cab/2)-moments[:,10]
            block[:,4]=moments[:,3]*(cb+k*cab/2)-moments[:,11]
            block[:,5]=moments[:,0]*cab-moments[:,8]
            if scale:block[:,6]=moments[:,4]*cab-moments[:,12]
            block[:,-1]=moments[:,5]*cab-moments[:,13]
            dli+=block;li+=moments[:,0]
        return -float(c@np.log(li)+constant)/n,-(c/li)@dli/n
    return objective,len(h)


def fit(y,q,scale,x0,fixed_sigma=None):
    objective,nh=objective_factory(y,q,scale)
    bounds=BOUNDS if scale else BOUNDS[:6]+BOUNDS[7:]
    if fixed_sigma is None:
        opt=minimize(objective,x0,jac=True,method='L-BFGS-B',bounds=bounds,options=RULE['optimizer'])
    else:
        def reduced(x):
            val,grad=objective(np.r_[x,fixed_sigma]);return val,grad[:-1]
        opt=minimize(reduced,x0[:-1],jac=True,method='L-BFGS-B',bounds=bounds[:-1],options=RULE['optimizer'])
        opt.x=np.r_[opt.x,fixed_sigma];opt.fun,fullgrad=objective(opt.x);opt.jac=fullgrad
    _,sa,sb,r,g,k,sg=base.unpack(opt.x,ind=True,scale=scale)
    active=[i for i,(lo,hi) in enumerate(bounds) if min(abs(opt.x[i]-lo),abs(opt.x[i]-hi))<1e-5]
    projected=opt.jac.copy()
    for i in active:
        lo,hi=bounds[i]
        if (opt.x[i]-lo<1e-5 and projected[i]>0) or (hi-opt.x[i]<1e-5 and projected[i]<0):projected[i]=0
    if fixed_sigma is not None:projected[-1]=0
    pars=dict(sigma_A_hat=sa,sigma_B_hat=sb,rho_hat=r,Gamma_hat=g,kappa_hat=k,sigma_gamma_hat=sg,
              log_likelihood=-opt.fun*len(y),max_abs_gradient=float(np.max(abs(opt.jac))),iterations=int(opt.nit))
    return dict(opt=opt,objective=objective,parameters=pars,q=q,rich=False,ind=True,scale=scale,
                optimizer_converged=bool(opt.success),accepted_stationary=bool(opt.success and max(abs(projected))<2e-4),
                parameter_count=len(opt.x),histories=nh,at_bounds=active,
                projected_score=float(max(abs(projected))))


def record(f):
    return dict(parameters=f['parameters'],x=f['opt'].x,objective_per_consumer=float(f['opt'].fun),
                score_per_consumer=f['opt'].jac,projected_score_per_consumer=f['projected_score'],
                at_bounds=f['at_bounds'],sigma_u_boundary=bool(f['opt'].x[-1]<.001),
                optimizer_converged=f['optimizer_converged'],accepted_stationary=f['accepted_stationary'],
                optimizer_message=str(f['opt'].message))


def multistart(y,q,scale,fixed_sigma=None):
    starts=STARTS if scale else [np.r_[x[:6],x[7]] for x in STARTS]
    fits=[fit(y,q,scale,x.copy(),fixed_sigma) for x in starts]
    best=max(range(3),key=lambda i:fits[i]['parameters']['log_likelihood'])
    ll=[f['parameters']['log_likelihood'] for f in fits]
    levels=[]
    for value in sorted(ll):
        if not levels or value-levels[-1]>.01:levels.append(value)
    out=dict(Q=q,best_start=START_NAMES[best],best=record(fits[best]),
             fits={name:record(f) for name,f in zip(START_NAMES,fits)},
             parameter_range_across_starts={p:float(np.ptp([f['parameters'][p] for f in fits])) for p in POI},
             objective_mode_count=len(levels),suboptimal_start_count=sum(max(ll)-v>.01 for v in ll))
    return fits[best],out


def panel_task(task):
    label,seed,k,sg,q,with_stats=task;y=base.simulate_panel(seed,k,sg);models={};best={}
    for name,scale in [('encompassing',True),('Eq17',False)]:
        best[name],models[name]=multistart(y,q,scale)
        if with_stats:
            # Cutpoints belong to each fitted latent-taste distribution, not observed token use.
            d=base.decile_integrals(best[name]['opt'].x,ind=True,scale=scale)
            models[name]['best']['elasticities_integral']={key:d[key] for key in ['low_intensity_elasticity','top_decile_elasticity','overall_elasticity']}
    tests={}
    if with_stats:
        tests['wald']=base.kappa_wald(best['encompassing'])
        e,r=best['encompassing'],best['Eq17'];stat=2*(e['parameters']['log_likelihood']-r['parameters']['log_likelihood'])
        regular=bool(stat>=-1e-6 and e['accepted_stationary'] and r['accepted_stationary'] and not e['at_bounds'] and not r['at_bounds'])
        tests['likelihood_ratio']=dict(statistic=stat,regular_interior_conditions=regular,
            nominal_chi1_p=float(chi2.sf(max(0,stat),1)) if regular else None,
            rejects_5pct=bool(stat>chi2.ppf(.95,1)) if regular else None,
            note='Signed kappa=0 is interior; no half-chi-square mixture. Common sigma_u nuisance boundary, other parameter boundaries, nonstationarity or nesting failure withhold the regular chi1 p-value. Finite-Q integration and local modes can still invalidate nominal calibration; null replications are a size diagnostic.')
    return dict(panel=label,seed=seed,Q=q,kappa_DGP=k,sigma_u_DGP=sg,models=models,tests=tests)


def profile_task(task):
    label,seed,k,sg,q=task;y=base.simulate_panel(seed,k,sg);models={}
    for name,scale in [('encompassing',True),('Eq17',False)]:
        models[name]=[dict(sigma_u=value,**multistart(y,q,scale,value)[1]) for value in RULE['profile_sigma_u_grid']]
    return dict(panel=label,seed=seed,Q=q,models=models)


def interval(k,n):
    return [0. if k==0 else float(beta.ppf(.025,k,n-k+1)),1. if k==n else float(beta.ppf(.975,k+1,n-k))] if n else None


def rates(values):
    valid=[v for v in values if v is not None];k=sum(valid);n=len(valid)
    return dict(rejections=k,valid=n,total=len(values),unavailable=len(values)-n,
                nominal_rate_mean=k/n if n else None,exact_binomial_95_interval=interval(k,n))


def summarize(rows,old):
    out={}
    for model in ['encompassing','Eq17']:
        records=[r['models'][model] for r in rows];stats={}
        for p in POI:
            v=np.array([r['best']['parameters'][p] for r in records]);stats[p]=dict(mean=float(v.mean()),mcse=float(v.std(ddof=1)/np.sqrt(len(v))))
        for p in ['low_intensity_elasticity','top_decile_elasticity','overall_elasticity']:
            v=np.array([r['best']['elasticities_integral'][p] for r in records]);stats[p]=dict(mean=float(v.mean()),mcse=float(v.std(ddof=1)/np.sqrt(len(v))))
        paired={}
        if old is not None:
            for p in POI:
                v=np.array([r['best']['parameters'][p]-b[p] for r,b in zip(records,old[model])]);paired[p]=dict(mean=float(v.mean()),mcse=float(v.std(ddof=1)/np.sqrt(len(v))))
        out[model]=dict(parameters=stats,paired_minus_retained_Q13=paired,
            boundary_best_count=sum(r['best']['sigma_u_boundary'] for r in records),
            any_parameter_boundary_best_count=sum(bool(r['best']['at_bounds']) for r in records),
            failed_best_count=sum(not r['best']['accepted_stationary'] for r in records),
            local_mode_panel_count=sum(r['objective_mode_count']>1 for r in records),
            suboptimal_start_count=sum(r['suboptimal_start_count'] for r in records),
            all_outcomes_included=True)
    out['wald']=rates([r['tests']['wald']['rejects_kappa_zero_single'] for r in rows])
    out['LR_regular_interior_only']=rates([r['tests']['likelihood_ratio']['rejects_5pct'] for r in rows])
    return out


def scenarios(t):
    rows=[dict(name='baseline',delta=base.DELTA[t].copy(),Gamma=base.GAMMA[t].copy(),service_sd_multiplier=1.,focal_sd_multiplier=1.)]
    for kind,values,ses in [('delta',base.DELTA[t],base.DELTA_SE[t]),('Gamma',base.GAMMA[t],base.GAMMA_SE[t])]:
        for i in range(len(values)):
            for sign in [-1,1]:
                row=dict(name=f'{kind}_{i}_{"plus" if sign>0 else "minus"}_SE',delta=base.DELTA[t].copy(),Gamma=base.GAMMA[t].copy(),service_sd_multiplier=1.,focal_sd_multiplier=1.)
                row[kind][i]+=sign*ses[i];rows.append(row)
    for st in [.8,.9,1.,1.1,1.2]:
        for sg in [.8,.9,1.,1.1,1.2]:
            rows.append(dict(name=f'SD_service_{st}_focal_{sg}',delta=base.DELTA[t].copy(),Gamma=base.GAMMA[t].copy(),service_sd_multiplier=st,focal_sd_multiplier=sg))
    return rows


def elasticity_from_moments(sums,cross,n):
    mean=sums/n;cov=(cross-np.outer(sums,sums)/n)/(n-1);e=mean[0]/mean[1]
    grad=np.array([1/mean[1],-e/mean[1]]);se=float(np.sqrt(max(0,grad@cov@grad/n)))
    return dict(elasticity=float(e),mcse=se,integration_only_95_interval=[float(e-1.96*se),float(e+1.96*se)])


def eval_scenario(z,t,s):
    cov=base.CORR*base.SIGMA[:,None]*base.SIGMA[None,:]
    theta=(z[:,:4]@np.linalg.cholesky(cov).T)*s['service_sd_multiplier']
    sd=base.SIGMA_G.copy();sd[1]*=s['focal_sd_multiplier']
    p=base.full_probabilities(theta,z[:,4:]*sd,t,delta=s['delta'],mean_gamma=s['Gamma'])
    pa=p@base.CHOICES[:,1];po=p@base.CHOICES[:,0]
    return np.c_[-base.ALPHA*20*(p[:,6]-pa*po),pa]


def confirmation_task(task):
    t,s=task;rng=np.random.default_rng(20261101);sums=np.zeros(2);cross=np.zeros((2,2));n=4000000
    for _ in range(40):
        z=rng.normal(size=(100000,10));v=eval_scenario(z,t,s);sums+=v.sum(axis=0);cross+=v.T@v
    return dict(quarter=base.QUARTERS[t],name=s['name'],draws=n,seed=20261101,**elasticity_from_moments(sums,cross,n))


def full_sensitivity(pool):
    # Same screen sequence as adversary; its plug-in IF SE is explicitly an iid-scale
    # trigger heuristic on QMC draws, not a valid randomized-QMC error estimate.
    z=ndtri(qmc.Sobol(10,scramble=True,seed=20261101).random_base2(18))
    screen={};tasks=[]
    for t in [0,1]:
        rows=[]
        for s in scenarios(t):
            v=eval_scenario(z,t,s);m=elasticity_from_moments(v.sum(axis=0),v.T@v,len(z));e=m['elasticity'];se=m['mcse']
            flip=bool(rows and np.sign(e)!=np.sign(rows[0]['elasticity']))
            near=abs(e)<=3*se
            confirm=s['name']=='baseline' or flip or near
            rows.append(dict(**s,**m,screen_mcse_label='IID-scale influence heuristic for QMC screening only',screen_sign_differs_from_baseline=flip,within_3_screen_mcse_of_zero=near,confirm=confirm))
            if confirm:tasks.append((t,s))
        screen[base.QUARTERS[t]]=rows
    print(f'Sensitivity: {len(tasks)} confirmations at R4000000',flush=True)
    confirmed=list(pool.map(confirmation_task,tasks))
    return dict(evidence_class='PUBLISHED_PARAMETER_SCENARIOS',not_parameter_probabilities=True,
        screen=dict(draws=2**18,seed=20261101,method='One common scrambled Sobol sequence',quarters=screen),
        confirmations=confirmed,confirmation_rule='Baseline plus EVERY screen sign difference from baseline or absolute elasticity <=3 iid-scale screen IF MCSE. Fixed 4000000 iid common draws, seed 20261101; no sign-dependent stopping.',
        limits='Scenarios, not probabilities or confidence regions. Missing SD/correlation SEs and joint estimation covariance. Competing-bundle means are perturbed in the full eleven-choice denominator. Four-choice rounding checks do not protect this claim.')


def validate_streamed_objective():
    y=base.simulate_panel(base.SEED+60000,k=1.1,sg=1.);checks=[]
    for scale in [True,False]:
        ref=base.panel_fit(y,q=13,ind=True,scale=scale);obj,_=objective_factory(y,13,scale)
        for start in STARTS:
            x=start if scale else np.r_[start[:6],start[7]]
            a,g=obj(x);b,h=ref['objective'](x)
            checks.append(dict(scale=scale,objective_gap=abs(a-b),score_gap=float(max(abs(g-h)))))
            assert abs(a-b)<1e-12 and max(abs(g-h))<1e-11
    return checks


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--workers',type=int,default=min(6,os.cpu_count() or 1));parser.add_argument('--output',default='data/results_robustness.json');parser.add_argument('--checkpoint-prefix',default='data/retained_round1/robustness');args=parser.parse_args()
    started=perf_counter();print('RULE '+json.dumps(RULE,sort_keys=True),flush=True)
    validation=validate_streamed_objective()
    frozen_bytes=(ROOT/'data/retained_round1/results_Q13.json').read_bytes();frozen=json.loads(frozen_bytes)
    refs=[('original_reference',base.SEED,1.1,0.),('amended_reference',base.SEED+60000,1.1,1.),('amended_replication_1',base.SEED+60001,1.1,1.)]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        tasks=[(*ref,q,False) for ref in refs for q in LADDER]
        walk=[]
        for row in pool.map(panel_task,tasks):
            walk.append(row);(ROOT/(args.checkpoint_prefix+'_walk_checkpoint.json')).write_text(json.dumps(base.serializable(walk),indent=2,sort_keys=True)+'\n');print(f'Ladder {row["panel"]} Q{row["Q"]}',flush=True)
        by={(r['panel'],r['Q']):r for r in walk};comparisons=[]
        for q,qn in zip(LADDER[:-1],LADDER[1:]):
            checks=[]
            for ref in refs:
                for model in ['encompassing','Eq17']:
                    a,b=by[ref[0],q]['models'][model],by[ref[0],qn]['models'][model]
                    change={p:abs(a['best']['parameters'][p]-b['best']['parameters'][p]) for p in POI}
                    stable=all(v<CHANGE_TOL for v in change.values()) and all(v<CHANGE_TOL for r in [a,b] for v in r['parameter_range_across_starts'].values()) and all(f['accepted_stationary'] for r in [a,b] for f in r['fits'].values())
                    checks.append(dict(panel=ref[0],model=model,change_to_next=change,passes=stable))
            comparisons.append(dict(Q=q,next_Q=qn,checks=checks,passes=all(c['passes'] for c in checks)))
        iq=next((r['Q'] for r in comparisons if r['passes']),None);runq=iq if iq is not None else LADDER[-1]
        print(f'Interpretive Q={iq}; replication audit Q={runq}',flush=True)
        # Profiles at both retained low order and the interpretive/fallback audit Q.
        profiles=[]
        for row in pool.map(profile_task,[(*ref,q) for ref in refs for q in sorted({13,runq})]):
            profiles.append(row);(ROOT/(args.checkpoint_prefix+'_profiles_checkpoint.json')).write_text(json.dumps(base.serializable(profiles),indent=2,sort_keys=True)+'\n');print('Profile '+row['panel']+' Q'+str(row['Q']),flush=True)
        print('Profiles complete',flush=True)
        power=list(pool.map(panel_task,[(f'power_{r}',base.SEED+60000+r,1.1,1.,runq,True) for r in range(1,31)]))
        print('Power panels complete',flush=True)
        null=list(pool.map(panel_task,[(f'null_{r}',base.SEED+50000+r,0.,1.5,runq,True) for r in range(30)]))
        print('Null panels complete',flush=True)
        old=frozen['monte_carlo_scale_complementarity']['encompassing_estimator_power']['parameter_estimates_by_draw']
        # Original null retained only kappa. A paired Q13 multistart null audit below
        # supplies every requested parameter and preserves those original kappa draws.
        null13=list(pool.map(panel_task,[(f'null_{r}',base.SEED+50000+r,0.,1.5,13,True) for r in range(30)]))
        oldnull={m:[r['models'][m]['best']['parameters'] for r in null13] for m in ['encompassing','Eq17']}
        sensitivity=full_sensitivity(pool)
    result=dict(schema_version=SCHEMA,rule=RULE,objective_validation=validation,
        retained_Q13_sha256=hashlib.sha256(frozen_bytes).hexdigest(),
        estimator_stability=dict(**base.MARK,interpretive_Q=iq,rule_settled=iq is not None,replication_audit_Q=runq,
            status='REFERENCE_RULE_SETTLED' if iq is not None else 'NUMERICALLY_UNRESOLVED',
            comparisons=comparisons,reference_walk=walk,sigma_u_profiles=profiles,
            power=dict(panels=power,summary=summarize(power,old)),null=dict(panels=null,summary=summarize(null,oldnull)),
            null_Q13_multistart=dict(panels=null13,summary=summarize(null13,None)),
            paired_Q13_note='Power paired against original retained single-start Q13; null paired against new best-of-three Q13 because original null did not retain full parameter vectors. Original null kappa retained verbatim below.',
            original_Q13_null=frozen['monte_carlo_scale_complementarity']['false_positive_check'],
            inference_limit='All Wald and chi1 rates nominal; local/global integration not certified by reference rule, and boundary nuisance fits have no regular LR p-value. No calibrated boundary bootstrap performed. All failures and boundary fits retained.'),
        full_model_sensitivity=sensitivity,provenance=dict(blas_threads=1,worker_count_independent=True,
            reduction='Fixed node blocks and ordered task results; workers never combine floating point partial sums.',
            computational_compromise=None,elapsed_excluded_from_json=True))
    data=(json.dumps(base.serializable(result),indent=2,sort_keys=True,allow_nan=False)+'\n').encode()
    (ROOT/args.output).write_bytes(data)
    print(f'Runtime {perf_counter()-started:.3f}s; sha256 {hashlib.sha256(data).hexdigest()}; interpretive_Q={iq}; rule_settled={iq is not None}',flush=True)

if __name__=='__main__':main()
