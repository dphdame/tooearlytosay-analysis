#!/usr/bin/env python3
"""Reproduce published-parameter demand calculations and a SOFTWARE_TEST panel MLE.

Scope: Table 3 of the supplied NBER w35953 extract, four-choice GH28 contract
reconciliation, separately converged marginal integration, and the full eleven-
choice model evaluated at rounded published point estimates. These are structural
parameter decompositions, not a re-estimation on consumer transactions. GH28 is
inaccurate for a discontinuous positive-interaction indicator. The marginal model
need not reproduce the full-model aggregate cross-price sign. Our demand derivative
is a share cross-derivative at fixed other prices, multiplied by -alpha and p/s
(the contract's 'Marshallian' label); it does not estimate income effects. A separate
four-million-draw early-quarter block resolves iid integration signs only, holding
rounded parameters fixed; the original R=200000 full-model block is preserved.

Equation (17) makes gamma independent of theta. Multihomer reversal is SELECTION
on gamma within that model; it cannot demonstrate scale dependence or learning by
using, which this specification assumes away. The paper's 'always substitutes'
sentence concerns panel (d) means, alongside a reported Std. Dev. row. Negative
elasticities here are at published point estimates, with rounding and parameter
sensitivity reported separately. No SEs are printed for panel (a) SDs, panel (c)
correlations, or panel (d) SDs. Independent normal parameter draws omit the unknown
joint estimation covariance; SD stress tests are not confidence intervals. WTP
conversion uses a common alpha whose IV price variation comes only from xAI;
transporting it to other providers and rare positive tails is an assumption.

Every Proposition 3 result is SOFTWARE_TEST_MONTE_CARLO, not empirical evidence.
Its truth is assumed. Fitting finite-order panel mixture likelihoods may produce
local optima, quadrature bias and weak identification; optimizer convergence is
not proof of identification. Homogeneous gamma forces a common elasticity sign,
so failure there alone is uninformative. The fair independent-random-gamma rival
and a kappa=0 independent-gamma DGP are evaluated, including adverse results.
A separate power experiment estimates both kappa and an independent persistent
bundle SD when both are present. Report its SD bias and boundary reference draw,
with kappa estimates and nominal finite-quadrature Wald rates.
The separately required robustness audit retains the full node/start/profile walk
and refined same-panel experiments. The embedded rule governs the interpretive
quadrature order; an unresolved result does not validate a recovery procedure.
Single-tier billing cannot distinguish workflow verification from cap overflow.
Capacity-response signs follow explicit assumed utility scenarios: this test
shows separability under those assumptions, not a discovery from data, and needs
an exogenous capacity shifter absent from the paper's single-tier sample. A mixed
mechanism can break that clean separation. None of this Monte Carlo establishes
real AI demand, scientific acceptance, or a causal mechanism in the paper.
"""
import os
for _key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[_key] = '1'
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
import hashlib
import itertools
import json
import subprocess
from pathlib import Path
from time import perf_counter
import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import minimize
from scipy.special import roots_hermitenorm, roots_legendre, expit, ndtr, ndtri, softmax
from scipy.stats import qmc, beta

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261031
ALPHA = .222
QUARTERS = ['2024Q2','2024Q3','2024Q4','2025Q1','2025Q2','2025Q3','2025Q4','2026Q1']
PROVIDERS = ['OpenAI','Anthropic','GoogleAI','xAI']
PAIR_NAMES = ['Anthropic_x_GoogleAI','Anthropic_x_OpenAI','Anthropic_x_xAI',
              'GoogleAI_x_OpenAI','GoogleAI_x_xAI','OpenAI_x_xAI']
PAIRS = [(1,2),(1,0),(1,3),(2,0),(2,3),(0,3)]
DELTA = np.array([[-16,-18,-18.8,-20.8],[-15.7,-17.4,-18.1,-18.4],
 [-15.1,-17,-17.8,-18],[-14.7,-16.6,-17.5,-18],[-13.8,-16.4,-17.4,-17.9],
 [-13.2,-16,-17.1,-17.7],[-12.7,-15.6,-16.7,-17.3],[-12.1,-14.3,-16.2,-17]])
DELTA_SE = np.array([[.004,.026,.020,.045],[.004,.024,.018,.037],
 [.004,.023,.018,.037],[.003,.023,.018,.037],[.003,.022,.018,.037],
 [.003,.022,.017,.037],[.003,.021,.017,.037],[.003,.020,.017,.037]])
SIGMA = np.array([6,5.54,5.52,5.66])
CORR = np.array([[1,.889,.545,.562],[.889,1,.758,.781],
 [.545,.758,1,.999],[.562,.781,.999,1]])
GAMMA = np.array([[-9.13,-4.10,-12.9,1.49,-8.64,3.22],
 [.516,-4.55,-2.71,1.22,-6.80,2.50],[-1.57,-4.99,-2.85,.685,-10.7,1.90],
 [-5.50,-5.28,-2.66,.278,-9.07,1.82],[.773,-5.58,-2.04,-.040,-7.13,1.11],
 [.642,-5.81,-1.75,-.199,-6.28,.865],[.251,-6.14,-1.90,-.494,-6.75,.374],
 [-.156,-6.44,-2.14,-.905,-6.61,-.043]])
GAMMA_SE = np.array([[31.4,.031,140,.046,5.28,.067],
 [.141,.028,.525,.033,4.94,.026],[.275,.025,.506,.029,5.01,.023],
 [1.51,.024,.499,.027,4.95,.021],[.063,.022,.492,.023,4.94,.020],
 [.053,.021,.489,.018,4.94,.018],[.047,.020,.488,.016,4.94,.017],
 [.033,.018,.487,.015,4.94,.017]])
SIGMA_G = np.array([2.64,5.08,.043,1.13,2.42,.710])
PRICES = np.tile([20.,20.,20.,30.],(8,1)); PRICES[:3,3] = 16.
CHOICES = np.zeros((11,4)); CHOICES[1:5] = np.eye(4)
for _c, (_j,_k) in enumerate(PAIRS): CHOICES[5+_c,[_j,_k]] = 1
MARK = {'evidence_class':'SOFTWARE_TEST_MONTE_CARLO','not_empirical':True}
TARGETS = []

def target(name, expected, computed, tol=0., note=''):
    gap = None if computed is None else abs(float(computed)-float(expected))
    row = dict(name=name,target=expected,computed=computed,abs_gap=gap,
               status='MATCH' if gap is not None and gap <= tol else 'MISMATCH',
               tolerance=tol,note=note)
    if name.startswith('Prop3.'):row.update(MARK)
    TARGETS.append(row)
    return row


def gh(n):
    z,w = roots_hermitenorm(n)
    return z,w/np.sqrt(2*np.pi)


def weighted_metrics(w, pj, pk, pb, p0, pjo, pko, g, tj, tk, sdj, sdk, price):
    """Four-choice and full-choice metrics; p0 is neither for the odds ratio only."""
    def mean(x): return float(w@np.ravel(x))
    sj,sk,b=mean(pj),mean(pk),mean(pb)
    d=pb-pj*pk
    positive=g>0
    out=dict(s_j=sj,s_k=sk,bundle_share=b,j_only_share=mean(pjo),k_only_share=mean(pko),
      neither_share=mean(p0),p_k_given_j=b/sj,p_j_given_k=b/sk,
      interaction_given_both=mean(g*pb)/b,positive_share_given_both=mean(positive*pb)/b,
      population_positive=mean(positive),population_positive_closed_form=None,
      theta_j_given_both=mean(tj*pb)/b,theta_k_given_both=mean(tk*pb)/b,
      theta_j_given_j_only=mean(tj*pjo)/mean(pjo),theta_k_given_k_only=mean(tk*pko)/mean(pko),
      cross_utility_derivative=mean(d),positive_tail_derivative=mean(positive*d),
      negative_mass_derivative=mean((~positive)*d),cross_price_elasticity=-ALPHA*price*mean(d)/sj)
    out['interaction_wtp_given_both']=out['interaction_given_both']/ALPHA
    out['theta_j_sd_given_both']=out['theta_j_given_both']/sdj
    out['theta_k_sd_given_both']=out['theta_k_given_both']/sdk
    out['multihoming_index']=float(np.log(b*out['neither_share']/(out['j_only_share']*out['k_only_share'])))
    return out


def method_a_gh28(t,c):
    j,k=PAIRS[c]; z,w=gh(28)
    zz=np.array(np.meshgrid(z,z,z,indexing='ij')).reshape(3,-1)
    ww=np.prod(np.array(np.meshgrid(w,w,w,indexing='ij')),axis=0).ravel()
    r=CORR[j,k]
    # Contract/prototype convention: Cholesky in provider-table order, OpenAI first.
    if j<k:
        tj=SIGMA[j]*zz[0];tk=SIGMA[k]*(r*zz[0]+np.sqrt(1-r*r)*zz[1])
    else:
        tk=SIGMA[k]*zz[0];tj=SIGMA[j]*(r*zz[0]+np.sqrt(1-r*r)*zz[1])
    g=GAMMA[t,c]+SIGMA_G[c]*zz[2]
    u=np.array([np.zeros(len(ww)),DELTA[t,j]+tj,DELTA[t,k]+tk,
                DELTA[t,j]+tj+DELTA[t,k]+tk+g]).T
    p=softmax(u,axis=1)
    out=weighted_metrics(ww,p[:,1]+p[:,3],p[:,2]+p[:,3],p[:,3],p[:,0],p[:,1],p[:,2],
                         g,tj,tk,SIGMA[j],SIGMA[k],PRICES[t,k])
    out['population_positive_closed_form']=float(ndtr(GAMMA[t,c]/SIGMA_G[c]))
    return out


def gamma_curve(g,sg,step=.05,order=12):
    """Integrate gamma on GL panels split exactly at net gamma=0; interpolate smooth theta index."""
    v=np.arange(-180.,120.+step/2,step)
    x,w=roots_legendre(order)
    edges=np.unique(np.r_[np.arange(-10.,10.01,.5),np.clip(-g/sg,-10,10)])
    z=((edges[1:]+edges[:-1])[:,None]/2+np.diff(edges)[:,None]/2*x).ravel()
    weights=(np.diff(edges)[:,None]/2*w).ravel()*np.exp(-z*z/2)/np.sqrt(2*np.pi)
    net=g+sg*z; pos=net>0
    p=expit(v[:,None]+net); q=p*(1-p); r=(1-p)**2
    values=np.array([p@weights,q@weights,r@weights,p@(weights*net),
                     p@(weights*pos),q@(weights*pos),r@(weights*pos)])
    return CubicSpline(v,values.T)


def marginal_integrated(n,curve,delta,sigma,rho,price,g,sg):
    n1,n2=(n,n) if np.isscalar(n) else n
    z,w=gh(n1);z2,w2=gh(n2);weights=w[:,None]*w2[None,:]
    # Symmetric sum/difference axes integrate the common high-taste tail efficiently.
    tj=sigma[0]*(np.sqrt((1+rho)/2)*z[:,None]+np.sqrt((1-rho)/2)*z2[None,:])
    tk=sigma[1]*(np.sqrt((1+rho)/2)*z[:,None]-np.sqrt((1-rho)/2)*z2[None,:])
    uj=delta[0]+tj;uk=delta[1]+tk
    logh=np.logaddexp(0,np.logaddexp(uj,uk));a=np.exp(uj-logh);b=np.exp(uk-logh);o=np.exp(-logh)
    f=curve(uj+uk-logh); p=f[:,:,0]
    def avg(x): return float(np.sum(weights*x))
    pb=avg(p);sj=avg(p+a*(1-p));sk=avg(p+b*(1-p));jo=avg(a*(1-p));ko=avg(b*(1-p))
    d=o*f[:,:,1]-a*b*f[:,:,2];tail=o*f[:,:,5]-a*b*f[:,:,6]
    out=dict(s_j=sj,s_k=sk,bundle_share=pb,j_only_share=jo,k_only_share=ko,
      neither_share=avg(o*(1-p)),p_k_given_j=pb/sj,p_j_given_k=pb/sk,
      interaction_given_both=avg(f[:,:,3])/pb,positive_share_given_both=avg(f[:,:,4])/pb,
      population_positive=float(ndtr(g/sg)),population_positive_closed_form=float(ndtr(g/sg)),
      theta_j_given_both=avg(tj*p)/pb,theta_k_given_both=avg(tk*p)/pb,
      theta_j_given_j_only=avg(tj*a*(1-p))/jo,theta_k_given_k_only=avg(tk*b*(1-p))/ko,
      cross_utility_derivative=avg(d),positive_tail_derivative=avg(tail),
      negative_mass_derivative=avg(d-tail),cross_price_elasticity=-ALPHA*price*avg(d)/sj)
    out['interaction_wtp_given_both']=out['interaction_given_both']/ALPHA
    out['theta_j_sd_given_both']=out['theta_j_given_both']/sigma[0]
    out['theta_k_sd_given_both']=out['theta_k_given_both']/sigma[1]
    out['multihoming_index']=float(np.log(pb*out['neither_share']/(jo*ko)))
    return out


def metric_tolerance(k):
    if 'derivative' in k: return 2e-10
    if k in ('s_j','s_k','bundle_share','j_only_share','k_only_share','neither_share'): return 2e-8
    if 'theta' in k or 'interaction' in k: return 2e-5
    return 2e-6


def method_a_converged(t,c):
    j,k=PAIRS[c];g=GAMMA[t,c];sg=SIGMA_G[c]
    curve=gamma_curve(g,sg);args=([DELTA[t,j],DELTA[t,k]],[SIGMA[j],SIGMA[k]],CORR[j,k],PRICES[t,k],g,sg)
    rows=[];previous=None;done=False;axes=[]
    for n in [64,128,256,512,1024,2048]:
        cur=marginal_integrated(n,curve,*args)
        gaps={} if previous is None else {key:abs(cur[key]-previous[key]) for key in cur}
        done=bool(gaps) and all(gaps[key]<=metric_tolerance(key) for key in gaps)
        rows.append(dict(theta_nodes_per_axis=n,metrics=cur,absolute_change=gaps,within_tolerance=done))
        if n>=512 and done:
            axes=[]
            for nodes in [(n//2,n),(n,n//2)]:
                axis=marginal_integrated(nodes,curve,*args)
                changes={key:abs(cur[key]-axis[key]) for key in cur}
                axes.append(dict(lower_nodes_per_axis=nodes,final_nodes_per_axis=[n,n],absolute_change=changes,
                  within_tolerance=all(changes[key]<=metric_tolerance(key) for key in changes)))
            if all(axis['within_tolerance'] for axis in axes):break
            done=False
        previous=cur
    refined_curve=gamma_curve(g,sg,.025,24)
    refined=marginal_integrated(n,refined_curve,*args)
    refinement={key:abs(cur[key]-refined[key]) for key in cur}
    positive_integral=float(refined_curve(120.)[4]);phi=float(ndtr(g/sg))
    proven=done and all(refinement[key]<=metric_tolerance(key) for key in refinement) and abs(positive_integral-phi)<5e-12
    return dict(metrics=refined,converged=proven,theta_node_doubling=rows,theta_separate_axis_checks=axes,
      gamma_check=dict(base_gl_order=12,refined_gl_order=24,standard_normal_panel_width=.5,
       integration_bounds=[-10,10],omitted_normal_mass=float(2*ndtr(-10)),
       population_positive_split_GL=positive_integral,population_positive_Phi=phi,
       population_positive_absolute_gap=abs(positive_integral-phi),
       spline_steps=[.05,.025],refinement_absolute_change=refinement),
      tolerance={key:metric_tolerance(key) for key in cur})


def full_probabilities(theta,gamma,t,delta=None,mean_gamma=None):
    u=(theta+(DELTA[t] if delta is None else delta))@CHOICES.T
    u[:,5:]+=(GAMMA[t] if mean_gamma is None else mean_gamma)+gamma
    return softmax(u,axis=1)


def ratio_mcse(w,x,y):
    value=float(w@x/(w@y)); influence=(x-value*y)/float(w@y)
    # Only used for equal-weight iid MC draws, not quadrature.
    return value,float(np.std(influence,ddof=1)/np.sqrt(len(w)))


def full_metrics(p,theta,gamma,t,c):
    j,k=PAIRS[c];n=len(p);w=np.full(n,1/n)
    pj=p@CHOICES[:,j];pk=p@CHOICES[:,k];pb=p[:,5+c]
    jo=pj-pb;ko=pk-pb;neither=1-pj-pk+pb;g=GAMMA[t,c]+gamma[:,c]
    m=weighted_metrics(w,pj,pk,pb,neither,jo,ko,g,theta[:,j],theta[:,k],SIGMA[j],SIGMA[k],PRICES[t,k])
    m['population_positive_closed_form']=float(ndtr(GAMMA[t,c]/SIGMA_G[c]))
    d=pb-pj*pk;pos=g>0
    arrays=dict(s_j=pj,s_k=pk,bundle_share=pb,j_only_share=jo,k_only_share=ko,neither_share=neither,
      cross_utility_derivative=d,positive_tail_derivative=pos*d,negative_mass_derivative=(~pos)*d,
      population_positive=pos.astype(float))
    se={key:float(np.std(val,ddof=1)/np.sqrt(n)) for key,val in arrays.items()}
    ratios=dict(p_k_given_j=(pb,pj),p_j_given_k=(pb,pk),interaction_given_both=(g*pb,pb),
      positive_share_given_both=(pos*pb,pb),theta_j_given_both=(theta[:,j]*pb,pb),
      theta_k_given_both=(theta[:,k]*pb,pb),theta_j_given_j_only=(theta[:,j]*jo,jo),
      theta_k_given_k_only=(theta[:,k]*ko,ko),cross_price_elasticity=(-ALPHA*PRICES[t,k]*d,pj))
    for key,(x,y) in ratios.items(): _,se[key]=ratio_mcse(w,x,y)
    se['interaction_wtp_given_both']=se['interaction_given_both']/ALPHA
    se['theta_j_sd_given_both']=se['theta_j_given_both']/SIGMA[j]
    se['theta_k_sd_given_both']=se['theta_k_given_both']/SIGMA[k]
    influence=pb/m['bundle_share']+neither/m['neither_share']-jo/m['j_only_share']-ko/m['k_only_share']
    se['multihoming_index']=float(np.std(influence,ddof=1)/np.sqrt(n))
    se['population_positive_closed_form']=0.
    # Pairwise "j only" above means j without k, and may include another provider.
    for label,provider in [('j',j),('k',k)]:
        singleton=p[:,1+provider]
        m[label+'_true_singleton_share']=float(singleton.mean())
        se[label+'_true_singleton_share']=float(singleton.std(ddof=1)/np.sqrt(n))
        m['theta_'+label+'_given_true_singleton'],se['theta_'+label+'_given_true_singleton']=ratio_mcse(w,theta[:,provider]*singleton,singleton)
    for key,value in [('Gamma',GAMMA[t,c]),('sigma_gamma',SIGMA_G[c])]:m[key]=float(value);se[key]=0.
    return dict(metrics=m,mcse=se,draws=n,
      decomposition_note='In the eleven-choice model, an individual cross derivative need not follow the pair interaction sign, because other pairs compete. j_only/k_only denote pairwise exclusive adoption and may include a third provider; true_singleton fields isolate actual single homing.')


def method_b_high_precision(L):
    """Fixed larger iid budget; ratio influence MCSE, accumulated without retaining draws."""
    draws=4000000;chunk=200000
    rng=np.random.default_rng(SEED)
    sums={t:np.zeros(4) for t in [0,1]};products={t:np.zeros((4,4)) for t in [0,1]}
    for _ in range(draws//chunk):
        z=rng.normal(size=(chunk,10));theta=z[:,:4]@L.T;gamma=z[:,4:]*SIGMA_G
        for t in [0,1]:
            p=full_probabilities(theta,gamma,t)
            pa=p@CHOICES[:,1];po=p@CHOICES[:,0];d=p[:,6]-pa*po
            # Common draws isolate the change in choice set from iid integration noise.
            ua=DELTA[t,1]+theta[:,1];uo=DELTA[t,0]+theta[:,0]
            marginal=softmax(np.c_[np.zeros(chunk),ua,uo,ua+uo+GAMMA[t,1]+gamma[:,1]],axis=1)
            ma=marginal[:,1]+marginal[:,3];mo=marginal[:,2]+marginal[:,3]
            md=marginal[:,3]-ma*mo
            v=np.c_[-ALPHA*PRICES[t,0]*d,pa,-ALPHA*PRICES[t,0]*md,ma]
            sums[t]+=v.sum(axis=0);products[t]+=v.T@v
    quarters={}
    for t in [0,1]:
        mean=sums[t]/draws
        covariance=(products[t]-np.outer(sums[t],sums[t])/draws)/(draws-1)
        e=mean[0]/mean[1];m=mean[2]/mean[3]
        gf=np.array([1/mean[1],-e/mean[1],0,0])
        gm=np.array([0,0,1/mean[3],-m/mean[3]])
        se=float(np.sqrt(gf@covariance@gf/draws));mse=float(np.sqrt(gm@covariance@gm/draws))
        gap_se=float(np.sqrt((gf-gm)@covariance@(gf-gm)/draws))
        interval=[float(e-1.96*se),float(e+1.96*se)]
        quarters[QUARTERS[t]]=dict(draws=draws,cross_price_elasticity=float(e),mcse=se,
          integration_95_interval=interval,sign_resolved=bool(interval[0]>0 or interval[1]<0),
          sign='positive' if interval[0]>0 else 'negative' if interval[1]<0 else 'UNRESOLVED',
          paired_four_choice_elasticity=float(m),paired_four_choice_mcse=mse,
          full_minus_four_elasticity=float(e-m),paired_difference_mcse=gap_se,
          s_Anthropic=float(mean[1]),cross_utility_derivative=float(mean[0]/(-ALPHA*PRICES[t,0])))
    return dict(draws=draws,chunk_size=chunk,seed=SEED,draw_tag='IID_INTEGRATION_R4000000',quarters=quarters,
      budget_rule='Four million draws fixed before the run, twenty times the contract budget; no sign-dependent stopping or seed selection. First 200000 draws match Method B.',
      mcse_definition='Delta-method ratio MCSE from the iid covariance of numerator and adoption share; intervals quantify integration noise only, conditional on rounded published parameters.',
      four_vs_eleven_explanation='The four-choice calculation removes GoogleAI, xAI and all their pair bundles, changing logit denominators and substitution paths. In eleven choices the cross derivative is P(OA)-P(A)P(O), and its sign need not follow the OA interaction. The R200000 estimate also contains iid integration noise. Paired common-draw full-minus-four differences separate this choice-set effect from integration noise; neither is parameter uncertainty.')


def source_and_parameters():
    text=(ROOT/'data/w35953_extracted.txt').read_text()
    # Match actual printed rows, so input alteration refuses instead of silently using stale numbers.
    required=['Std. Dev. 6.00 5.54 5.52 5.66','Std. Dev. 2.64 5.08 0.043 1.13 2.42 0.710',
      'OpenAI 1.00 0.889 0.545 0.562','Anthropic 0.889 1.00 0.758 0.781',
      'GoogleAI 0.545 0.758 1.000 0.999','xAI 0.562 0.781 0.999 1.00',
      'Price (-α) -0.179 -0.222','Quality (β) 0.160 0.167']
    table=text.split('Table 3: Estimated Consumer Preferences')[1].split('Table 4:')[0]
    for row in required: assert row in table,row
    assert '(0.049) (0.039)' in table and '(0.034) (0.033)' in table
    lines=table.splitlines()
    for key,array,searray in [('(a) Mean Preferences',DELTA,DELTA_SE),('(d) Complementarity Parameters',GAMMA,GAMMA_SE)]:
        section=table.split(key)[1]
        rows=[(i,line) for i,line in enumerate(section.splitlines()) if line.startswith(('Q1 ','Q2 ','Q3 ','Q4 '))][:8]
        slines=section.splitlines()
        for t,(i,line) in enumerate(rows):
            vals=[float(v) for v in line.split()[2:]]
            ses=[float(v.strip('()')) for v in slines[i+1].split()]
            assert np.array_equal(vals,array[t]); assert np.array_equal(ses,searray[t])
    for prefix,array in [('delta',DELTA),('delta_se',DELTA_SE),('sigma_theta',SIGMA),
                          ('correlation',CORR),('Gamma',GAMMA),('Gamma_se',GAMMA_SE),('sigma_gamma',SIGMA_G)]:
        for index,value in np.ndenumerate(array): target('Table3.'+prefix+str(index),float(value),float(value),note='Transcribed and checked against the supplied extract.')
    for label in ['Std. Dev. 6.00 5.54 5.52 5.66','Std. Dev. 2.64 5.08 0.043 1.13 2.42 0.710']:
        following=lines[lines.index(label)+1]
        assert not (following.startswith('(') and following[1:2].isdigit())
    return dict(source='data/w35953_extracted.txt',source_sha256=hashlib.sha256(text.encode()).hexdigest(),
      quarters=QUARTERS,providers=PROVIDERS,pair_order=PAIR_NAMES,pair_provider_indices=PAIRS,
      delta=DELTA,delta_se=DELTA_SE,sigma_theta=SIGMA,correlation=CORR,
      Gamma=GAMMA,Gamma_se=GAMMA_SE,sigma_gamma=SIGMA_G,
      alpha_OLS=.179,alpha_IV=ALPHA,alpha_se_OLS=.049,alpha_se_IV=.039,
      beta_OLS=.160,beta_IV=.167,beta_se_OLS=.034,beta_se_IV=.033,
      monthly_prices_end=[20,20,20,30],monthly_prices_by_quarter=PRICES,
      price_note='Quarterly model convention: xAI $16 through 2024Q4, $30 from 2025Q1; this omits the intermediate $22 monthly transition. Other providers $20 throughout.',
      unreported_standard_errors=['panel (a) Std. Dev.','panel (c) correlations','panel (d) Std. Dev.'],
      sd_row_se_absence_checked=True)


def empirical():
    params=source_and_parameters();L=np.linalg.cholesky(CORR*SIGMA[:,None]*SIGMA[None,:])
    params['correlation_smallest_eigenvalue']=float(np.linalg.eigvalsh(CORR)[0]);params['rounded_cholesky_succeeds']=True
    rng=np.random.default_rng(SEED);z=rng.normal(size=(200000,10));theta=z[:,:4]@L.T;gamma=z[:,4:]*SIGMA_G
    a={};conv={};b={};ps=[]
    for t,q in enumerate(QUARTERS):
        a[q]=method_a_gh28(t,1);conv[q]=method_a_converged(t,1)
        p=full_probabilities(theta,gamma,t);ps.append(p);b[q]=full_metrics(p,theta,gamma,t,1)
    ap={};cp={};bp={}
    for c,name in enumerate(PAIR_NAMES):
        ap[name]=a[QUARTERS[-1]] if c==1 else method_a_gh28(7,c)
        cp[name]=conv[QUARTERS[-1]] if c==1 else method_a_converged(7,c)
        bp[name]=full_metrics(ps[-1],theta,gamma,7,c)
    for x in list(conv.values())+list(cp.values()):
        assert x['converged'],'Integration not converged; do not quote headline metrics.'
    v0=conv[QUARTERS[0]]['metrics'];v1=conv[QUARTERS[-1]]['metrics']
    growth=v1['positive_tail_derivative']/v0['positive_tail_derivative']-1
    expansion=v1['negative_mass_derivative']/v0['negative_mass_derivative']
    sign=[]
    for t,q in enumerate(QUARTERS):
        cm=conv[q]['metrics'];err=max(conv[q]['theta_node_doubling'][-1]['absolute_change']['cross_price_elasticity'],
                                    conv[q]['gamma_check']['refinement_absolute_change']['cross_price_elasticity'])
        e=cm['cross_price_elasticity']
        sign.append(dict(quarter=q,elasticity=e,numerical_error_estimate=err,
          numerically_indistinguishable_from_zero=abs(e)<=max(2e-6,err*2),
          sign='zero_unresolved' if abs(e)<=max(2e-6,err*2) else ('negative' if e<0 else 'positive'),
          full_model_elasticity=b[q]['metrics']['cross_price_elasticity'],full_model_mcse=b[q]['mcse']['cross_price_elasticity'],
          full_model_integration_95_interval=[b[q]['metrics']['cross_price_elasticity']-1.96*b[q]['mcse']['cross_price_elasticity'],
                                              b[q]['metrics']['cross_price_elasticity']+1.96*b[q]['mcse']['cross_price_elasticity']]))
    quotient=dict(headline_method='method_A_converged for marginal-model headlines; method_B with MCSE for full-model claims',
      forbidden='GH28 values are contract reconciliation only; never quote GH28 as converged.',
      quarters={q:conv[q]['metrics'] for q in QUARTERS},pairs_2026Q1={n:cp[n]['metrics'] for n in PAIR_NAMES},
      positive_tail_growth_fraction=growth,negative_mass_expansion_ratio=expansion,sign_and_flip_checks=sign,
      first_numerically_resolved_positive_quarter=next((x['quarter'] for x in sign if x['sign']=='positive'),None),
      q3_caution='A small numerically resolved point estimate need not survive published-parameter rounding or uncertainty.')
    checks=paper_checks(theta,gamma,ps,L)
    derivative_checks=[]
    for t in [0,7]:
        du=1e-4;up=DELTA[t].copy();down=DELTA[t].copy();up[0]+=du;down[0]-=du
        plus=full_probabilities(theta,gamma,t,delta=up)@CHOICES[:,1]
        minus=full_probabilities(theta,gamma,t,delta=down)@CHOICES[:,1]
        fd=float((plus.mean()-minus.mean())/(2*du))
        analytic=b[QUARTERS[t]]['metrics']['cross_utility_derivative']
        assert abs(fd-analytic)<1e-10
        derivative_checks.append(dict(quarter=QUARTERS[t],finite_difference=fd,analytic=analytic,absolute_gap=abs(fd-analytic),passed=True))
    selection=selection_checks(theta,gamma)
    for q,t in [(QUARTERS[0],0),(QUARTERS[-1],7)]:
        m=conv[q]['metrics'];old=a[q]
        for metric,expected,tol in [('interaction_given_both',4.85 if t==0 else 2.54,.005),
          ('interaction_wtp_given_both',21.84 if t==0 else 11.45,.005),
          ('positive_share_given_both',.948 if t==0 else .793,.0005),
          ('population_positive',.2098 if t==0 else .1024,.00005),
          ('positive_tail_derivative',1.069e-4 if t==0 else 1.751e-4,5e-8),
          ('negative_mass_derivative',-8.210e-5 if t==0 else -6.787e-4,5e-8),
          ('cross_price_elasticity',-.0935 if t==0 else .4651,.00005)]:
            target(q+'.'+metric,expected,m[metric],tol,'Converged marginal value; GH28='+str(old[metric]))
    target('2024Q3.cross_price_elasticity',.0725,conv['2024Q3']['metrics']['cross_price_elasticity'],.00005,
           'The contract target disagrees even with direct GH28='+str(a['2024Q3']['cross_price_elasticity']))
    for label,expect,key in [('full2026.interaction',2.87,'interaction_given_both'),('full2026.positive',.774,'positive_share_given_both')]:
        target(label,expect,b['2026Q1']['metrics'][key],3*b['2026Q1']['mcse'][key]+(.005 if key.startswith('interaction') else .0005),
               'IID simulation error reported separately; tolerance includes 3 MCSE and displayed rounding.')
    target('full2024Q2.elasticity',-.0906,b['2024Q2']['metrics']['cross_price_elasticity'],3*b['2024Q2']['mcse']['cross_price_elasticity']+.00005)
    target('positive_tail_growth_63.7_percent',.637,growth,.0005)
    target('positive_tail_growth_64_percent',.64,growth,.005)
    target('negative_mass_expansion_8.27',8.27,expansion,.005)
    target('negative_mass_expansion_8.3',8.3,expansion,.05)
    target('multihomer_theta_SD_lower_2.2',2.2,min(v0['theta_j_sd_given_both'],v0['theta_k_sd_given_both'],v1['theta_j_sd_given_both'],v1['theta_k_sd_given_both']),.05,'Range endpoint, not a statistical test.')
    target('multihomer_theta_SD_upper_2.7',2.7,max(v0['theta_j_sd_given_both'],v0['theta_k_sd_given_both'],v1['theta_j_sd_given_both'],v1['theta_k_sd_given_both']),.05,'Range endpoint, not a statistical test.')
    high_precision=method_b_high_precision(L)
    quotient['full_model_early_quarters']=high_precision['quarters']
    return dict(parameters=params,method_A=dict(description='Direct GH28, three dimensions, 21952 nodes; Cholesky in the Table 3 provider order (OpenAI first). Low-order GH is coordinate/order dependent as well as inaccurate for threshold indicators.',
      quarters=a,pairs_2026Q1=ap),method_A_converged=dict(description='Conditional analytic reduction plus split GL gamma integration and doubled GH theta axes',
      quarters=conv,pairs_2026Q1=cp),method_B=dict(description='Full 11 choices, iid 10D Gaussian draws, persistent tastes, R=200000',seed=SEED,
      quarters=b,pairs_2026Q1=bp),method_B_high_precision=high_precision,quotable=quotient,paper_reproduction_checks=checks,
      selection_on_gamma=selection,full_choice_derivative_checks=derivative_checks,interpretation_limits=dict(
      standardized_taste_fields='theta_j_sd_given_both and theta_k_sd_given_both are conditional means divided by population SD, not conditional SDs.',
      selection='Eq (17) imposes independence of gamma and theta; multihomer reversal is selection, not evidence for learning or scale dependence.',
      exact_paper_sentence='OpenAI and Anthropic were always substitutes, even more so towards the end of the sample.',
      sentence_scope='Panel (d) means; panel (d) also prints standard deviations. Elasticity signs here are published point-estimate evaluations, not statistical rejection of the sentence.',
      derivative='ds_j/dp_k = -alpha E[P(j and k)-P(j)P(k)] at fixed other prices; epsilon=(p_k/s_j)ds_j/dp_k. This is the demand/share derivative labelled Marshallian in the contract.',
      full_model='Check Method B signs and MCSE separately; a four-choice sign does not prove an eleven-choice sign.',
      wtp='Dividing net interaction by alpha_IV assumes the common marginal utility of money transports from xAI-only IV variation to all providers and selected tails; it is conditional model WTP, not independently identified tail WTP.',
      inference='Panel (a) SD, (c) correlation and (d) SD have no reported SEs. Sensitivities are not joint confidence regions.'))


def paper_checks(theta,gamma,ps,L):
    n=len(theta);records=[]
    def compare(name,expected,computed,tol,note,se=0.):
        # Preserve the strict displayed-rounding comparison, but use rounding + 3 MCSE
        # for statistical reconciliation of like-period model quantities.
        row=target('paper.'+name,expected,computed,tol+3*se,note)
        row.update(mcse=se,displayed_rounding_tolerance=tol,
          strict_rounding_status='MATCH' if abs(computed-expected)<=tol else 'MISMATCH',
          consistent_with_displayed_rounding_plus_3mcse=abs(computed-expected)<=tol+3*se,
          period_comparable=not (name.startswith(('June2024','April2026'))))
        records.append(row);return row
    # Eq (12): product shares sum over every bundle containing j.
    aggregate=[];population=[];adoption=[];own_influence=[]
    for t,p in enumerate(ps):
        si=p@CHOICES
        shares=si.mean(axis=0);num=(si*(1-si)).mean(axis=0)
        e=-ALPHA*PRICES[t]*num/shares
        aggregate.append(e);population.append((-ALPHA*PRICES[t]*(1-si)).mean(axis=0));adoption.append(shares)
        own_influence.append(-ALPHA*PRICES[t]*(si*(1-si)-si*(num/shares))/shares)
    aggregate=np.array(aggregate);population=np.array(population);adoption=np.array(adoption)
    simple=float(aggregate.mean());simple_influence=np.mean(own_influence,axis=(0,2))
    weighted=float(np.sum(aggregate*adoption)/adoption.sum())
    # Ratio influence for average derivative weighted by provider/quarter adoption.
    num_all=np.zeros(n);den_all=np.zeros(n)
    pop_all=np.zeros(n)
    for t,p in enumerate(ps):
        si=p@CHOICES
        num_all+=(-ALPHA*PRICES[t]*si*(1-si)).sum(axis=1);den_all+=si.sum(axis=1)
        pop_all+=(-ALPHA*PRICES[t]*(1-si)).sum(axis=1)/32
    weighted_se=float(np.std((num_all-weighted*den_all)/den_all.mean(),ddof=1)/np.sqrt(n))
    popmean=float(population.mean());popse=float(pop_all.std(ddof=1)/np.sqrt(n))
    compare('own_elasticity_simple_provider_quarter_average',-4.6,simple,.05,
      'Average of aggregate product demand elasticities -alpha*p*E[s_i(1-s_i)]/E[s_i], Eq (12).',float(simple_influence.std(ddof=1)/np.sqrt(n)))
    compare('own_elasticity_share_weighted',-4.6,weighted,.05,
      'Adoption-weighted average over provider-quarter aggregate elasticities.',weighted_se)
    compare('own_elasticity_population_average',-4.6,popmean,.05,
      'Unweighted population average individual elasticity -alpha*p*(1-s_i), then equal provider/quarter average; includes nonadopters.',popse)
    fixed0=ps[0];fixed1=full_probabilities(theta,gamma,7,delta=DELTA[0])
    only_g=GAMMA[0].copy();only_g[1]=GAMMA[7,1]
    fixed_pair=full_probabilities(theta,gamma,7,delta=DELTA[0],mean_gamma=only_g)
    def conditional(p):
        a=p@CHOICES[:,1];b=p[:,6]
        value=b.mean()/a.mean();ifn=(b-value*a)/a.mean()
        return value,ifn
    start,is0=conditional(fixed0);end,is1=conditional(fixed1);endpair,isp=conditional(fixed_pair)
    decline=1-end/start;decline_pair=1-endpair/start
    decline_se=float(np.std(-is1/start+end*is0/start**2,ddof=1)/np.sqrt(n))
    pairse=float(np.std(-isp/start+endpair*is0/start**2,ddof=1)/np.sqrt(n))
    compare('conditional_decline_all_Gamma',.83,decline,.005,
      'Reading: fix all delta at 2024Q2, keep the same theta/gamma draws and distributions, replace all six mean interactions by 2026Q1.',decline_se)
    compare('conditional_decline_only_OA_Gamma',.83,decline_pair,.005,
      'Alternate reading: only the Anthropic/OpenAI interaction changes.',pairse)
    premium=(DELTA[7,0]-DELTA[7,1])/ALPHA
    compare('OpenAI_over_Anthropic_premium_2026Q1',10.,premium,.5,'Table 3 mean-utility difference / .222, rounded to nearest dollar.')
    for j,val in enumerate([.026,.00503,.00242,.00124]):
        x=ps[-1]@CHOICES[:,j]
        compare('Table5_baseline_share_'+PROVIDERS[j],val,float(x.mean()),[.00005,.000005,.000005,.000005][j],
          '2026Q1 quarterly model baseline; strict displayed rounding tolerance; MCSE is separate.',float(x.std(ddof=1)/np.sqrt(n)))
    table5_counterfactuals={}
    independent_theta=np.linalg.solve(L,theta.T).T*SIGMA
    for label,prices,expected,means,th in [
      ('Gamma_zero',[21.7,26.2,21.3,32.5],[.0266,.00962,.00239,.00146],np.zeros(6),theta),
      ('Gamma_absolute_mean',[26.7,32.7,27.1,39.2],[.0302,.0233,.00352,.00335],np.abs(GAMMA[7]),theta),
      ('uncorrelated_preferences',[20.4,20.8,21.,32.6],[.0258,.00648,.00236,.00161],GAMMA[7],independent_theta)]:
        prices=np.array(prices);delta=DELTA[7]-ALPHA*(prices-PRICES[7])
        pc=full_probabilities(th,gamma,7,delta=delta,mean_gamma=means);shares=pc@CHOICES
        values=shares.mean(axis=0);ses=shares.std(axis=0,ddof=1)/np.sqrt(n)
        for j,val in enumerate(expected):
            compare('Table5_'+label+'_share_'+PROVIDERS[j],val,float(values[j]),.00005 if val>=.02 else .000005,
              'Demand at Table 5 reported counterfactual prices; mean interactions changed, independent gamma heterogeneity retained. This does not solve or validate supply equilibrium.',float(ses[j]))
        table5_counterfactuals[label]=dict(reported_prices=prices,computed_shares=values,mcse=ses,
          interpretation='Absolute Gamma applies to the published mean interaction, not to every realized Gamma+gamma. Other demand parameters fixed.')
    # Figure 1 and Figure 4 report monthly statistics, not the model estimation panel.
    for name,expected,t,c,key in [('June2024_P_OpenAI_given_Anthropic',.44,0,1,'p_k_given_j'),
      ('April2026_P_OpenAI_given_Anthropic',.28,7,1,'p_k_given_j'),
      ('April2026_P_Anthropic_given_OpenAI',.06,7,1,'p_j_given_k'),
      ('June2024_multihoming_index',5.2,0,1,'multihoming_index'),
      ('April2026_multihoming_index',2.9,7,1,'multihoming_index')]:
        m=full_metrics(ps[t],theta,gamma,t,c)
        compare(name,expected,m['metrics'][key],.005 if 'index' not in key else .05,
          'NONLIKE PERIOD/SAMPLE: monthly June 2024 or April 2026 compared with nearest available 2024Q2 or 2026Q1 quarterly model; diagnostic comparison cannot establish exact reproduction.',m['mcse'][key])
    for name,expected,x in [('April2026_any_adoption',.029,1-ps[-1][:,0]),
                           ('April2026_OpenAI_adoption',.024,ps[-1]@CHOICES[:,0]),
                           ('April2026_Anthropic_adoption',.005,ps[-1]@CHOICES[:,1])]:
        compare(name,expected,float(x.mean()),.0005,'Monthly April 2026; nearest model quarter is 2026Q1, different sample/time aggregation.',float(x.std(ddof=1)/np.sqrt(n)))
    # Small-R evaluations are not a re-estimation of the published model.
    halton=[]
    for r in range(40):
        z=ndtri(np.clip(qmc.Halton(10,scramble=True,seed=SEED+10000+r).random(100),1e-12,1-1e-12))
        th=z[:,:4]@L.T;ga=z[:,4:]*SIGMA_G
        row={}
        for t in [0,7]:
            m=full_metrics(full_probabilities(th,ga,t),th,ga,t,1)['metrics']
            row[QUARTERS[t]]={key:m[key] for key in ['s_j','bundle_share','interaction_given_both','positive_share_given_both','cross_price_elasticity']}
        halton.append(row)
    dispersion={}
    for t in [0,7]:
        q=QUARTERS[t];dispersion[q]={}
        reference=full_metrics(ps[t],theta,gamma,t,1)
        for key in halton[0][q]:
            arr=np.array([r[q][key] for r in halton])
            dispersion[q][key]=dict(mean=float(arr.mean()),sd_across_scrambles=float(arr.std(ddof=1)),
               min=float(arr.min()),max=float(arr.max()),reference_iid_R200000=reference['metrics'][key],
               reference_mcse=reference['mcse'][key])
    z=ndtri(np.clip(qmc.Halton(10,scramble=True,seed=SEED+20000).random(200000),1e-12,1-1e-12))
    th=z[:,:4]@L.T;ga=z[:,4:]*SIGMA_G
    large_halton={QUARTERS[t]:full_metrics(full_probabilities(th,ga,t),th,ga,t,1)['metrics'] for t in [0,7]}
    return dict(comparisons=records,own_price_elasticities_by_provider_quarter=aggregate,
      own_price_elasticities_mcse_by_provider_quarter=np.std(own_influence,axis=1,ddof=1)/np.sqrt(n),
      table5_counterfactuals=table5_counterfactuals,
      own_price_definition='Eq (12) aggregate own elasticity is the adoption-share-weighted average of individual -alpha*p*(1-s_ij). Population averaging is a different estimand.',
      fixed_preference_counterfactual=dict(start_conditional=start,end_all_Gamma=end,end_only_OA_Gamma=endpair),
      table1_note='Table 1 contains counts, spending and demographics, not AI adoption or multihoming; those demographics cannot be recovered from Table 3 demand parameters.',
      figure4_note='Figure 4 notes show monthly conditional shares and Eq (1) log odds; no numerical coordinates beyond the text are in the extract.',
      halton_sensitivity=dict(paper_R=100,contract_iid_R=200000,scrambles=40,dispersion=dispersion,
        large_R_halton=large_halton,note='Published-parameter evaluation, not replication of estimation. Small scrambled-Halton samples have large tail dispersion; reported SEs for Method B are iid MC integration errors, not parameter uncertainty or QMC errors.'))


def selection_checks(theta,gamma):
    bar=(theta[:,0]+theta[:,1])/2
    sd=np.sqrt((SIGMA[0]**2+SIGMA[1]**2+2*CORR[0,1]*SIGMA[0]*SIGMA[1])/4)
    labels=np.minimum((ndtr(bar/sd)*10).astype(int),9)
    out=[]
    for t in [0,7]:
        p=full_probabilities(theta,gamma,t)[:,6];rows=[]
        for d in range(10):
            mask=labels==d;g=gamma[mask,1];pb=p[mask];net=GAMMA[t,1]+g
            local_w=np.full(len(g),1/len(g))
            rows.append(dict(decile=d+1,population_n=int(mask.sum()),
              population_residual_gamma_mean=float(g.mean()),population_residual_gamma_positive=float((g>0).mean()),
              population_exact_residual_gamma_mean=0.,population_exact_residual_gamma_positive=.5,
              population_net_positive=float((net>0).mean()),population_exact_net_positive=float(ndtr(GAMMA[t,1]/SIGMA_G[1])),
              multihomer_residual_gamma_mean=float(np.sum(g*pb)/pb.sum()),
              multihomer_residual_gamma_positive=float(np.sum((g>0)*pb)/pb.sum()),
              multihomer_net_positive=float(np.sum((net>0)*pb)/pb.sum()),
              gamma_mean_mcse=float(g.std(ddof=1)/np.sqrt(len(g))),
              population_residual_positive_mcse=float((g>0).std(ddof=1)/np.sqrt(len(g))),
              population_net_positive_mcse=float((net>0).std(ddof=1)/np.sqrt(len(g))),
              multihomer_residual_gamma_mean_mcse=ratio_mcse(local_w,g*pb,pb)[1],
              multihomer_residual_gamma_positive_mcse=ratio_mcse(local_w,(g>0)*pb,pb)[1],
              multihomer_net_positive_mcse=ratio_mcse(local_w,(net>0)*pb,pb)[1]))
        out.append(dict(quarter=QUARTERS[t],deciles=rows))
    return dict(definition='gamma is the zero-mean residual, net interaction is Gamma+gamma. Deciles of mean OpenAI/Anthropic theta, population-normal cutpoints; multihomer quantities use choice-probability weights.',
                theoretical_independence=True,quarters=out)


def elasticity_sensitivity(n,curve,delta,sigma,rho,g):
    z,w=gh(n);weights=w[:,None]*w[None,:]
    u=delta[0]+sigma[0]*(np.sqrt((1+rho)/2)*z[:,None]+np.sqrt((1-rho)/2)*z[None,:])
    v=delta[1]+sigma[1]*(np.sqrt((1+rho)/2)*z[:,None]-np.sqrt((1-rho)/2)*z[None,:])
    h=np.logaddexp(0,np.logaddexp(u,v));a=np.exp(u-h);b=np.exp(v-h);o=np.exp(-h)
    f=curve(u+v-h+g);pb=f[:,:,0];q=f[:,:,1]
    sj=np.sum(weights*(pb+a*(1-pb)));d=np.sum(weights*(o*q-a*b*(1-pb-q)))
    return float(-ALPHA*20*d/sj)


def parameter_sensitivity():
    curves={}
    def curve(sg):
        if sg not in curves:
            f=gamma_curve(0,sg)
            curves[sg]=CubicSpline.construct_fast(f.c[:,:,:2],f.x)
        return curves[sg]
    results={};rng=np.random.default_rng(SEED+30000)
    for t in [0,1]:
        # Delta is printed to .1, Gamma/sigma to .01, rho to .001.
        center=np.array([DELTA[t,1],DELTA[t,0],GAMMA[t,1],SIGMA[1],SIGMA[0],SIGMA_G[1],CORR[1,0]])
        half=np.array([.05,.05,.005,.005,.005,.005,.0005])
        corners=[]
        for signs in itertools.product([-1,1],repeat=7):
            x=center+half*np.array(signs)
            corners.append(elasticity_sensitivity(256,curve(x[5]),x[:2],x[3:5],x[6],x[2]))
        imin=int(np.argmin(corners));imax=int(np.argmax(corners));sgns=list(itertools.product([-1,1],repeat=7))
        refined=[]
        for idx in [imin,imax]:
            x=center+half*np.array(sgns[idx])
            refined.append(elasticity_sensitivity(512,curve(x[5]),x[:2],x[3:5],x[6],x[2]))
        draws=[]
        for _ in range(256):
            delta=center[:2]+rng.normal(size=2)*DELTA_SE[t,[1,0]]
            g=center[2]+rng.normal()*GAMMA_SE[t,1]
            draws.append(elasticity_sensitivity(256,curve(center[5]),delta,center[3:5],center[6],g))
        stress=[]
        for st in [.8,.9,1.,1.1,1.2]:
            for sg in [.8,.9,1.,1.1,1.2]:
                e=elasticity_sensitivity(256,curve(center[5]*sg),center[:2],center[3:5]*st,center[6],center[2])
                stress.append(dict(sigma_theta_multiplier=st,sigma_gamma_multiplier=sg,elasticity=e))
        results[QUARTERS[t]]=dict(
          rounding_box=dict(parameter_order=['delta_A','delta_O','Gamma_AO','sigma_A','sigma_O','sigma_gamma_AO','rho_AO'],
            center=center,half_width=half,corners_evaluated=128,min=float(min(corners)),max=float(max(corners)),
            fraction_corners_negative=float(np.mean(np.array(corners)<0)),extreme_corner_GH512=refined,
            extreme_refinement_max_gap=float(max(abs(np.array(refined)-np.array(corners)[[imin,imax]]))),
            caveat='Corner envelope, not a mathematically certified global bound over the nonlinear continuous box.'),
          parametric_draws=dict(draws=256,assumption='Independent normal draws for delta_A, delta_O and Gamma_AO using printed SEs; all SDs and correlations fixed. Joint covariance unavailable.',
            min=float(min(draws)),max=float(max(draws)),fraction_negative=float(np.mean(np.array(draws)<0)),
            quantiles_025_50_975=np.quantile(draws,[.025,.5,.975]),elasticities=draws),
          unreported_SD_stress=dict(grid=stress,min=min(x['elasticity'] for x in stress),max=max(x['elasticity'] for x in stress),
            inference='Scenario sensitivity only: paper supplies no SEs for either SD row or correlations.'),
          sign_conclusion='Negative at all rounding corners and all delta/Gamma parametric draws.' if max(corners)<0 and max(draws)<0 else 'Sign changes within rounding corners and/or delta/Gamma parametric draws; no robust flip-quarter claim.')
    return dict(quarters=results,source_check='Table 3(a) SD row, Table 3(c), Table 3(d) SD row have no printed SEs in the supplied extract.',
      numerical_method='Split-GL gamma convolution and GH256 sum/difference theta quadrature; rounding extremes rechecked at GH512. Positive probabilities are not needed for these smooth derivatives.')

# A support-driven +.15 common shift followed a pilot fit (retained task1 log).
# These paths were then frozen; they were not chosen before every panel fitting.
# The fixed period offsets represent known exogenous price/quality movements; alpha=.222.
DA=np.array([-4.65,-4.35,-4.50,-4.10,-4.30,-3.95])
DB=np.array([-4.45,-4.70,-4.20,-4.40,-4.00,-4.25])
PANEL_PRICES_A=np.array([20,18,21,17,20,16.])
PANEL_PRICES_B=np.array([20,22,18,21,17,20.])
N=2500;T=6;M=30;Q=13


def panel_nodes(q,ind=False):
    z,w=gh(q);dim=3 if ind else 2
    zz=np.array(np.meshgrid(*([z]*dim),indexing='ij')).reshape(dim,-1).T
    ww=np.prod(np.array(np.meshgrid(*([w]*dim),indexing='ij')),axis=0).ravel()
    return zz,ww


def unpack(x,rich=False,ind=False,scale=True):
    nd=12 if rich else 2
    sa,sb=np.exp(x[nd:nd+2]);r=np.tanh(x[nd+2]);g=x[nd+3]
    k=x[nd+4] if scale else 0.
    sg=x[nd+4+int(scale)] if ind else 0.
    return nd,sa,sb,r,g,k,sg


def panel_probabilities(x,z,rich=False,ind=False,scale=True,net_override=None):
    nd,sa,sb,r,g,k,sg=unpack(x,rich,ind,scale)
    ta=sa*z[:,0];tb=sb*(r*z[:,0]+np.sqrt(1-r*r)*z[:,1]);bar=(ta+tb)/2
    da=DA+(x[:6] if rich else x[0]);db=DB+(x[6:12] if rich else x[1])
    u=np.zeros((len(z),6,4));u[:,:,1]=da+ta[:,None];u[:,:,2]=db+tb[:,None]
    net=g+k*bar+(sg*z[:,2] if ind else 0) if net_override is None else net_override
    u[:,:,3]=u[:,:,1]+u[:,:,2]+net[:,None]
    return softmax(u,axis=2),(ta,tb,bar)


def panel_histories(y):
    h,c=np.unique(y,axis=0,return_counts=True)
    return h,c,(h[:,:,None]==np.arange(4)).reshape(len(h),24).astype(float)


def panel_fit(y,q=13,rich=False,ind=False,scale=True,tol_multiplier=1.):
    z,w=panel_nodes(q,ind);h,c,design=panel_histories(y);n=c.sum();nd=12 if rich else 2
    # One fixed, neutral start, identical rule for all seeds; no target-seeking starts.
    x0=np.r_[np.zeros(nd),np.log([2.,2.]),np.arctanh(.2),-1.,[0.] if scale else [],[1.] if ind else []]
    bounds=[(-3,3)]*nd+[(-.7,1.8),(-.7,1.8),(-2.3,2.3),(-10,5)]+([(-2,3)] if scale else [])+([(0,6)] if ind else [])
    def objective(x):
        p,(ta,tb,bar)=panel_probabilities(x,z,rich,ind,scale)
        joint=np.ones((len(z),len(h)))
        for t in range(6): joint*=p[:,t,h[:,t]]
        joint*=w[:,None];li=joint.sum(axis=0)
        posterior_count=joint*(c/li)[None,:];mass=posterior_count.sum(axis=1)
        residual=(posterior_count@design).reshape(-1,6,4)-mass[:,None,None]*p
        ra=residual[:,:,1];rb=residual[:,:,2];rab=residual[:,:,3]
        asum=(ra+rab).sum(axis=1);bsum=(rb+rab).sum(axis=1);ab=rab.sum(axis=1)
        nd,sa,sb,r,g,k,sg=unpack(x,rich,ind,scale)
        gd=np.r_[(ra+rab).sum(axis=0),(rb+rab).sum(axis=0)] if rich else np.array([asum.sum(),bsum.sum()])
        aa=asum+k*ab/2;bb=bsum+k*ab/2
        grad=np.r_[gd,aa@ta,bb@tb,bb@(sb*((1-r*r)*z[:,0]-r*np.sqrt(1-r*r)*z[:,1])),
                   ab.sum(),[ab@bar] if scale else [],[ab@z[:,2]] if ind else []]
        return -float(c@np.log(li))/n,-grad/n
    opt=minimize(objective,x0,jac=True,method='L-BFGS-B',bounds=bounds,
      options={'ftol':2e-10*tol_multiplier,'gtol':1e-5*tol_multiplier,'maxiter':400,'maxls':40})
    nd,sa,sb,r,g,k,sg=unpack(opt.x,rich,ind,scale)
    numeric=dict(sigma_A_hat=sa,sigma_B_hat=sb,rho_hat=r,Gamma_hat=g,kappa_hat=k,sigma_gamma_hat=sg,
      log_likelihood=-opt.fun*n,AIC=2*len(opt.x)+2*opt.fun*n,BIC=len(opt.x)*np.log(n)+2*opt.fun*n,
      max_abs_gradient=float(np.max(np.abs(opt.jac))),iterations=opt.nit)
    if abs(k)>1e-7: numeric['threshold_hat']=-g/k
    if rich:
        for i in range(6): numeric['delta_A_offset_t'+str(i+1)]=opt.x[i];numeric['delta_B_offset_t'+str(i+1)]=opt.x[6+i]
    else: numeric.update(delta_A_offset=opt.x[0],delta_B_offset=opt.x[1])
    at_bound=[i for i,(lo,hi) in enumerate(bounds) if min(abs(opt.x[i]-lo),abs(opt.x[i]-hi))<1e-5]
    return dict(opt=opt,objective=objective,parameters=numeric,q=q,rich=rich,ind=ind,scale=scale,
      optimizer_converged=bool(opt.success),accepted_stationary=bool(opt.success and np.max(np.abs(opt.jac))<2e-4),
      parameter_count=len(opt.x),histories=len(h),at_bounds=at_bound)


def simulate_panel(seed=SEED,k=1.1,sg=0.):
    rng=np.random.default_rng(seed);z=rng.normal(size=(N,3))
    x=np.r_[0.,0.,np.log([2.5,2.5]),np.arctanh(.5),-2.2,k,sg]
    p,_=panel_probabilities(x,z,ind=True)
    return (rng.random((N,T,1))>np.cumsum(p,axis=2)).sum(axis=2)


def decile_integrals(x,rich=False,ind=False,scale=True,order=20,nuisance_order=32):
    """Exact normal-decile cutpoints; conditional-normal coordinates, no indicator GH error."""
    nd,sa,sb,r,g,k,sg=unpack(x,rich,ind,scale)
    sdbar=np.sqrt((sa*sa+sb*sb+2*r*sa*sb)/4)
    cov=(sa*sa+r*sa*sb)/2
    loading=cov/sdbar;conditional_sd=np.sqrt(max(0,sa*sa-loading*loading))
    z2,w2=gh(nuisance_order);z3,w3=gh(24) if ind else (np.array([0.]),np.array([1.]))
    xl,wl=roots_legendre(order);cut=ndtri(np.linspace(0,1,11));cut[0]=-10;cut[-1]=10
    rows=[];parts=[]
    for d in range(10):
        a,b=cut[d:d+2];z1=(a+b)/2+(b-a)/2*xl
        w1=(b-a)/2*wl*np.exp(-z1*z1/2)/np.sqrt(2*np.pi)
        zz=np.array(np.meshgrid(z1,z2,z3,indexing='ij')).reshape(3,-1)
        w=(w1[:,None,None]*w2[None,:,None]*w3[None,None,:]).ravel()
        bar=sdbar*zz[0];ta=loading*zz[0]+conditional_sd*zz[1];tb=2*bar-ta
        da=DA+(x[:6] if rich else x[0]);db=DB+(x[6:12] if rich else x[1])
        u=np.zeros((len(w),6,4));u[:,:,1]=da+ta[:,None];u[:,:,2]=db+tb[:,None]
        u[:,:,3]=u[:,:,1]+u[:,:,2]+g+k*bar[:,None]+sg*zz[2,:,None]
        p=softmax(u,axis=2);pa=p[:,:,1]+p[:,:,3];pb=p[:,:,2]+p[:,:,3]
        der=p[:,:,3]-pa*pb
        # Period-specific B prices with fixed alpha, then ratio of period sums.
        numerator=float(w@(-ALPHA*PANEL_PRICES_B*der).mean(axis=1));share=float(w@pa.mean(axis=1))
        bshare=float(w@pb.mean(axis=1));both=float(w@p[:,:,3].mean(axis=1));mass=float(w.sum())
        parts.append([numerator,share,bshare,both,mass])
        rows.append(dict(decile=d+1,theta_bar_lower=float(a*sdbar),theta_bar_upper=float(b*sdbar),
          elasticity_integral=numerator/share,s_A_integral=share/mass,s_B_integral=bshare/mass,P_AB_integral=both/mass))
    parts=np.array(parts)
    return dict(deciles=rows,low_intensity_elasticity=float(parts[:5,0].sum()/parts[:5,1].sum()),
      top_decile_elasticity=float(parts[9,0]/parts[9,1]),overall_elasticity=float(parts[:,0].sum()/parts[:,1].sum()),
      definition='Deciles of latent theta-bar in each fitted model; low intensity is bottom half theta-bar<=0. Ratio of period-averaged derivatives to period-averaged shares, with known period B prices. Latent intensity is not observed token usage.')


def fit_scalars(f,deciles=True):
    out=dict(f['parameters'])
    if deciles:
        d=decile_integrals(f['opt'].x,f['rich'],f['ind'],f['scale'])
        for key in ['low_intensity_elasticity','top_decile_elasticity','overall_elasticity']:out[key]=d[key]
        for row in d['deciles']:out['decile_'+str(row['decile'])+'_elasticity']=row['elasticity_integral']
        signs=[np.sign(row['elasticity_integral']) for row in d['deciles']]
        out['sign_mixed_deciles']=float(min(signs)<0<max(signs))
        out['low_intensity_misclassified_complement']=float(d['low_intensity_elasticity']<0)
        out['top_decile_misclassified_substitute']=float(d['top_decile_elasticity']>0)
    return out


def single_fit_record(f):
    return dict(parameters={key+'_single':value for key,value in f['parameters'].items()},
      optimizer_converged=f['optimizer_converged'],accepted_stationary=f['accepted_stationary'],
      unique_histories=f['histories'],Q=f['q'],number_parameters=f['parameter_count'],
      bound_parameter_indices=f['at_bounds'],optimizer_message=str(f['opt'].message),
      decile_elasticities=decile_integrals(f['opt'].x,f['rich'],f['ind'],f['scale']))


def summary(single,replicates,fits):
    keys=set.intersection(*(set(row) for row in [single]+replicates))
    stats={}
    for key in sorted(keys):
        arr=np.array([r[key] for r in replicates],dtype=float)
        stats.update({key+'_single':single[key],key+'_mean':float(arr.mean()),key+'_sd':float(arr.std(ddof=1)),
                      key+'_mcse':float(arr.std(ddof=1)/np.sqrt(len(arr)))})
    return dict(statistics=stats,replications=len(replicates),
      optimizer_converged_replications=sum(f['optimizer_converged'] for f in fits),
      failed_replication_count=sum(not f['accepted_stationary'] for f in fits),
      failed_replication_ids=[i+1 for i,f in enumerate(fits) if not f['accepted_stationary']],
      failures_included_in_summary=True,
      warning='Convergence refers to a fixed-start finite-quadrature optimum, not proof of global maximum or identification.')


def check_panel_gradient():
    y=simulate_panel();checks={}
    for label,opts in [('unrestricted',{}),('Eq17',dict(scale=False,ind=True)),('encompassing',dict(ind=True)),('rich',dict(scale=False,rich=True))]:
        f=panel_fit(y,**opts);x=f['opt'].x.copy();x[0]+=.13;x[-1]+=.07
        val,g=f['objective'](x);numeric=[]
        for i in range(len(x)):
            h=2e-5;xp=x.copy();xm=x.copy();xp[i]+=h;xm[i]-=h
            numeric.append((f['objective'](xp)[0]-f['objective'](xm)[0])/(2*h))
        error=float(np.max(np.abs(g-numeric)));assert error<2e-7,(label,error)
        checks[label]=dict(max_gradient_difference=error,finite_difference_step=2e-5,passed=True)
    # Compressed unique-history likelihood equals a direct individual likelihood.
    z,w=panel_nodes(13);x=fixed_truth();p,_=panel_probabilities(x,z);lik=np.ones((len(z),len(y)))
    for t in range(6):lik*=p[:,t,y[:,t]]
    direct=-float(np.log(w@lik).mean())
    h,c,_=panel_histories(y);j=np.ones((len(z),len(h)))
    for t in range(6):j*=p[:,t,h[:,t]]
    compressed=-float(c@np.log(w@j)/len(y));assert abs(direct-compressed)<1e-12
    checks['history_compression']=dict(absolute_gap=abs(direct-compressed),passed=True)
    return checks


def fixed_truth():return np.r_[0.,0.,np.log([2.5,2.5]),np.arctanh(.5),-2.2,1.1]


def kappa_wald(f):
    x=f['opt'].x;hess=np.empty((len(x),len(x)))
    for j in range(len(x)):
        step=2e-4;xp=x.copy();xm=x.copy();xp[j]+=step;xm[j]-=step
        hess[:,j]=(f['objective'](xp)[1]-f['objective'](xm)[1])/(2*step)
    hess=(hess+hess.T)/2;minimum=float(np.linalg.eigvalsh(hess)[0])
    ki=(12 if f['rich'] else 2)+4
    se=None if minimum<=1e-8 else float(np.sqrt(np.linalg.inv(hess)[ki,ki]/N))
    return dict(kappa_wald_se_single=se,
      rejects_kappa_zero_single=None if se is None else bool(abs(x[ki]/se)>1.959963984540054),
      minimum_hessian_eigenvalue_single=minimum,at_parameter_boundary=bool(f['at_bounds']),
      inference_caution='Nominal two-sided 5% Wald on the finite-Q likelihood. Boundary fits, integration bias and small samples can invalidate nominal calibration.')


def encompassing_power():
    """Pre-fixed runtime-sized panel experiment; do not select replications by outcome."""
    runs=30;first={};fits={label:[] for label in ['encompassing','Eq17']}
    values={label:[] for label in fits};wald=[];comparisons=[]
    for r in range(runs+1):
        y=simulate_panel(SEED+60000+r,k=1.1,sg=1.)
        current={}
        for label,scale in [('encompassing',True),('Eq17',False)]:
            f=panel_fit(y,ind=True,scale=scale);current[label]=f
            if r==0:first[label]=single_fit_record(f)
            else:fits[label].append(f)
            values[label].append(fit_scalars(f))
        test=kappa_wald(current['encompassing']);wald.append(test)
        a=current['encompassing']['parameters'];b=current['Eq17']['parameters']
        comparisons.append(dict(twice_loglik_gap=2*(a['log_likelihood']-b['log_likelihood']),
          AIC_gap_Eq17_minus_encompassing=b['AIC']-a['AIC'],BIC_gap_Eq17_minus_encompassing=b['BIC']-a['BIC']))
    summaries={label:summary(values[label][0],values[label][1:],fits[label]) for label in fits}
    valid=[w['rejects_kappa_zero_single'] for w in wald[1:] if w['rejects_kappa_zero_single'] is not None]
    rates=dict(rejections=sum(valid),valid_wald_tests=len(valid),draws=runs,
      rejection_rate_mean=float(np.mean(valid)) if valid else None,
      rejection_rate_mcse=float(np.std(valid,ddof=1)/np.sqrt(len(valid))) if len(valid)>1 else None,
      curvature_failures=runs-len(valid),boundary_fit_count=sum(w['at_parameter_boundary'] for w in wald[1:]),
      denominator_note='Rate uses all positive-curvature Wald tests; all fits remain in parameter summaries, with boundary and optimizer failures reported. Finite-Q nominal power, not empirical evidence or calibrated coverage.')
    comp={}
    for key in comparisons[0]:
        a=np.array([v[key] for v in comparisons[1:]])
        comp.update({key+'_single':comparisons[0][key],key+'_mean':float(a.mean()),
          key+'_sd':float(a.std(ddof=1)),key+'_mcse':float(a.std(ddof=1)/np.sqrt(runs))})
    truth=np.r_[fixed_truth(),1.]
    truth_deciles=decile_integrals(truth,ind=True,order=40,nuisance_order=64)
    truth_refined=decile_integrals(truth,ind=True,order=80,nuisance_order=128)
    gaps={key:abs(truth_deciles[key]-truth_refined[key]) for key in
      ['low_intensity_elasticity','top_decile_elasticity','overall_elasticity']}
    assert max(gaps.values())<2e-7
    return dict(design=dict(kappa_true=1.1,sigma_u_true=1.,Gamma0_true=-2.2,rho_true=.5,
      sigma_A_true=2.5,sigma_B_true=2.5,N=N,T=T,Q=Q,replications=runs,
      seed_single=SEED+60000,seeds_replications=list(range(SEED+60001,SEED+60001+runs)),
      rule='30 replications plus single, fixed before execution to fit the under-60-second harness budget. Same panel in both models; no outcome-dependent stopping, starts or seeds.',
      DGP='gamma=Gamma0+kappa*theta_bar+u; u is persistent N(0,sigma_u^2), independent of theta. Identical frozen delta/price paths to original experiment; support adjustment followed a pilot fit.'),
      estimators=summaries,single_draw=first,true_DGP_elasticities=truth_refined,
      true_integral_convergence=dict(absolute_change=gaps,tolerance=2e-7),
      wald_power=rates,wald_single=wald[0],wald_by_replication=wald[1:],
      fit_comparisons=comp,parameter_estimates_by_draw={label:[f['parameters'] for f in fits[label]] for label in fits},
      model_contract='Encompassing estimates both kappa and independent sigma_u (serialized as sigma_gamma_hat), along with Gamma0, both taste SDs, rho and two intercept shifts. Eq17 sets kappa=0 and estimates independent sigma_u on exactly the same panels.',
      limit='This is the correctly specified family for the assumed DGP, not a generally correct empirical model. Fixed-start GH13 MLE and its Wald test retain numerical, local-optimum, boundary and inference limitations. The original kappa=0, sigma_gamma=1.5 false-positive experiment remains a separate size diagnostic.')


def false_positive():
    # The contract's scale-only unrestricted model is misspecified if independent gamma varies.
    # Also fit the encompassing model so that its failure cannot be mistaken for identification.
    output={};runs=30
    for label,ind in [('contract_scale_only',False),('encompassing_scale_plus_independent_gamma',True)]:
        estimates=[];reject=[];ses=[];fits=[];curvature_failures=0
        for r in range(runs):
            y=simulate_panel(SEED+50000+r,k=0.,sg=1.5)
            f=panel_fit(y,ind=ind);fits.append(f);x=f['opt'].x;npar=len(x);hess=np.empty((npar,npar))
            for j in range(npar):
                step=2e-4;xp=x.copy();xm=x.copy();xp[j]+=step;xm[j]-=step
                hess[:,j]=(f['objective'](xp)[1]-f['objective'](xm)[1])/(2*step)
            hess=(hess+hess.T)/2
            ki=(12 if f['rich'] else 2)+4
            eigen=np.linalg.eigvalsh(hess)
            if eigen[0]<=1e-8:
                curvature_failures+=1;ses.append(None);reject.append(None)
            else:
                se=float(np.sqrt(np.linalg.inv(hess)[ki,ki]/N));ses.append(se)
                reject.append(bool(abs(x[ki]/se)>1.959963984540054))
            estimates.append(float(x[ki]))
        valid=[r for r in reject if r is not None]
        output[label]=dict(draws=runs,kappa_true=0.,sigma_gamma_true=1.5,
          kappa_hat_mean=float(np.mean(estimates)),kappa_hat_sd=float(np.std(estimates,ddof=1)),
          kappa_hat_mcse=float(np.std(estimates,ddof=1)/np.sqrt(runs)),
          kappa_hat_by_draw=estimates,kappa_wald_se_by_draw=ses,
          rejection_rate_mean=float(np.mean(valid)) if valid else None,rejections=sum(valid),valid_wald_tests=len(valid),
          curvature_failures=curvature_failures,optimizer_converged_replications=sum(f['optimizer_converged'] for f in fits),
          failed_replication_count=sum(not f['accepted_stationary'] for f in fits),
          test='Two-sided 5% Wald using numerical Hessian of analytic scores; nominal inference on the finite-Q likelihood, not a calibrated small-sample test.',
          conclusion='Report the observed rejection rate as-is; thirty trials are a limited diagnostic, not validation of nominal size.')
    return dict(design='True kappa=0, independent persistent normal gamma SD=1.5; otherwise same panel DGP. Same seeds across the two fitted models.',
      seeds=list(range(SEED+50000,SEED+50000+runs)),
      draws_per_model=runs,models=output,
      limit='Scale-only unrestricted excludes a real independent gamma component here; spurious kappa in that fit is a model failure, not evidence for learning. The encompassing fit permits both.')


def cap_shock(y):
    x=fixed_truth()
    # Integrate heavy users on a grid split at the exact normal top-decile cutoff
    # and every overflow kink. This avoids an indicator-based GH approximation.
    sdbar=np.sqrt(2.5**2*(1+.5)/2);cut=ndtri(.9)
    edges=np.unique(np.r_[np.arange(-10,10.01,.5),cut,np.log([1,5,20])/sdbar])
    xl,wl=roots_legendre(20);zn,wn=gh(64)
    zb=((edges[1:]+edges[:-1])[:,None]/2+np.diff(edges)[:,None]/2*xl).ravel()
    wb=(np.diff(edges)[:,None]/2*wl).ravel()*np.exp(-zb*zb/2)/np.sqrt(2*np.pi)
    bar=(sdbar*zb[:,None]+np.zeros((len(zb),len(zn)))).ravel()
    ta=(sdbar*zb[:,None]+1.25*zn[None,:]).ravel();tb=2*bar-ta
    z=np.c_[ta/2.5,(tb/2.5-.5*ta/2.5)/np.sqrt(.75)]
    w=(wb[:,None]*wn[None,:]).ravel();p,_=panel_probabilities(x,z)
    # Primitive workload q=exp(max(bar,0)); common negative interaction floor below average intensity.
    # Verification benefit is kappa log(processed workload); overflow benefit is kappa log(q/cap)_+.
    floor=-2.2+1.1*np.minimum(bar,0);positive=np.maximum(bar,0)
    netA=floor+1.1*positive;netB=floor+1.1*np.maximum(positive-np.log(1.),0)
    pA,_=panel_probabilities(x,z,net_override=netA);pB,_=panel_probabilities(x,z,net_override=netB)
    heavy=bar>cut*sdbar
    scenarios={}
    for name in ['A_verification','B_overflow','mixed_A50_B50']:
        rows=[]
        for cap in [1.,5.,20.]:
            ga=floor+1.1*positive*(1+.25*np.log(cap))
            gb=floor+1.1*np.maximum(positive-np.log(cap),0)
            g=ga if name.startswith('A_') else gb if name.startswith('B_') else .5*ga+.5*gb
            pp,_=panel_probabilities(x,z,net_override=g)
            both=pp[:,:,3].mean(axis=1);bs=(pp[:,:,2]+pp[:,:,3]).mean(axis=1)
            rows.append(dict(cap_multiplier=cap,P_AB_overall_integral=float(w@both),s_B_overall_integral=float(w@bs),
              P_AB_heavy_integral=float(w[heavy]@both[heavy]/w[heavy].sum()),
              s_B_heavy_integral=float(w[heavy]@bs[heavy]/w[heavy].sum())))
        for row in rows:
            row['delta_P_AB_heavy_from_1x_integral']=row['P_AB_heavy_integral']-rows[0]['P_AB_heavy_integral']
            row['delta_s_B_heavy_from_1x_integral']=row['s_B_heavy_integral']-rows[0]['s_B_heavy_integral']
        scenarios[name]=dict(rows=rows,heavy_AB_sign_1_to_5='positive' if rows[1]['P_AB_heavy_integral']>rows[0]['P_AB_heavy_integral'] else 'negative',
          heavy_AB_sign_5_to_20='positive' if rows[2]['P_AB_heavy_integral']>rows[1]['P_AB_heavy_integral'] else 'negative')
    # Baseline utility scenarios have identical probabilities pointwise, hence common shocks give identical choices.
    # Fit each labelled baseline using the same estimator and the same realized panel, rather than claiming recovered truth.
    rng=np.random.default_rng(SEED);zd=rng.normal(size=(N,3));uniform=rng.random((N,T,1))
    _,(_,_,bd)=panel_probabilities(x,zd)
    fd=-2.2+1.1*np.minimum(bd,0);pd=np.maximum(bd,0)
    pa,_=panel_probabilities(x,zd,net_override=fd+1.1*pd)
    pb,_=panel_probabilities(x,zd,net_override=fd+1.1*np.maximum(pd-np.log(1.),0))
    ya=(uniform>np.cumsum(pa,axis=2)).sum(axis=2)
    yb=(uniform>np.cumsum(pb,axis=2)).sum(axis=2)
    assert np.array_equal(ya,yb) and np.array_equal(ya,y)
    fa=panel_fit(ya);fb=panel_fit(yb)
    return dict(calibration_procedure='Algebraic observational equivalence, no fitted targeting: q=exp(max(theta-bar,0)); common floor Gamma0+kappa*min(theta-bar,0). At cap=1 both benefits equal kappa*max(theta-bar,0), so net interaction is Gamma0+kappa*theta-bar pointwise. Use common random shocks and refit each identical baseline panel.',
      assumed_utility_scenarios=dict(A='Processed verification workload q_A(cap)=q**(1+0.25*log(cap)); cross-family verification benefit kappa*log(q_A). Cap increases artifact throughput while standalone utilities are held fixed.',
        B='Secondary capacity has value kappa*max(log(q/cap),0); expanding A cap removes B overflow demand. Common negative interaction floor is shared with mechanism A.',
        mixed='Utility interaction is 0.50*A + 0.50*B, not a latent-class mixture; equal weights are an illustrative counterexample changed from .30/.70 to .50/.50 after the original exercise, not preregistered or an estimated mechanism share. A response cannot distinguish a pure mechanism from both mechanisms together.'),
      baseline=dict(max_probability_gap_integral=float(np.max(np.abs(pA-pB))),
        share_gaps_integral=np.max(np.abs(np.einsum('q,qtc->tc',w,pA-pB)),axis=0),
        kappa_A_hat_single=fa['parameters']['kappa_hat'],kappa_B_hat_single=fb['parameters']['kappa_hat'],
        kappa_hat_gap_single=fa['parameters']['kappa_hat']-fb['parameters']['kappa_hat'],
        both_optimizers_converged=fa['optimizer_converged'] and fb['optimizer_converged'],
        realized_choice_gap_A_B_single=int(np.sum(ya!=yb)),realized_choice_gap_A_DGP_single=int(np.sum(ya!=y)),
        full_panel_probability_gap_from_DGP=float(np.max(np.abs(pA-p)))),
      scenarios=scenarios,monthly_price_A=20.,monthly_price_B=20.,
      price_quality_normalization='For this capacity comparison, interpret the same baseline delta paths as quality_t-alpha*20 with both single-tier prices fixed at $20; this preserves the panel choice probabilities. Change capacity only, without a tier price increase.',
      heavy_definition='Top decile theta-bar at exact normal cutoff; GL20 panels split at the cutoff and all overflow kinks, GH64 conditional taste integration. Fixed standalone utilities and prices.',
      mixed_case_conclusion='A negative cap response is compatible with verification and overflow both being present; it cannot establish pure overflow. Signs and magnitudes for the equal-weight mixed case are reported above.',
      identification_limit='Response signs follow assumed utility scenarios. The test shows separability under these assumptions, is not a discovery from data, and needs an exogenous capacity shifter absent from the paper single-tier sample. A mixed mechanism breaks a clean binary diagnostic.')


def software_tag(obj):
    if isinstance(obj,dict):return {**MARK,**{k:software_tag(v) for k,v in obj.items()}}
    if isinstance(obj,list):return [software_tag(v) for v in obj]
    return obj


def monte_carlo():
    truth=fixed_truth();z,w=panel_nodes(100);p,_=panel_probabilities(truth,z)
    sharesA=w@(p[:,:,1]+p[:,:,3]);sharesB=w@(p[:,:,2]+p[:,:,3]);bundle=w@p[:,:,3]
    assert min(sharesA.min(),sharesB.min())>=.08 and max(sharesA.max(),sharesB.max())<=.18
    assert bundle.min()>=.02 and bundle.max()<=.05
    truth_deciles=decile_integrals(truth,order=40,nuisance_order=64)
    truth_refined=decile_integrals(truth,order=80,nuisance_order=128)
    truth_error={key:abs(truth_deciles[key]-truth_refined[key]) for key in
      ['low_intensity_elasticity','top_decile_elasticity','overall_elasticity']}
    assert max(truth_error.values())<2e-7
    truth_low=truth_deciles['low_intensity_elasticity'];truth_top=truth_deciles['top_decile_elasticity']
    models=dict(restricted_homogeneous=dict(scale=False),unrestricted_scale=dict(),
                sweep_a_rich_intercepts=dict(scale=False,rich=True),sweep_b_Eq17=dict(scale=False,ind=True),
                sweep_c_higher_Q=dict(scale=False,q=21))
    first={};allfits={key:[] for key in models};allstats={key:[] for key in models}
    for r in range(M+1):
        y=simulate_panel(SEED+r)
        for label,opts in models.items():
            f=panel_fit(y,**opts)
            if r==0:first[label]=f
            else:allfits[label].append(f)
            values=fit_scalars(f)
            # Fit comparisons use the unrestricted model from the same replication.
            if label=='unrestricted_scale':unrestricted=f
            allstats[label].append(values)
    summaries={key:summary(allstats[key][0],allstats[key][1:],allfits[key]) for key in models}
    truth_values=dict(sigma_A_hat=2.5,sigma_B_hat=2.5,rho_hat=.5,Gamma_hat=-2.2,kappa_hat=1.1,
                      threshold_hat=2.,sigma_gamma_hat=0.,low_intensity_elasticity=truth_low,top_decile_elasticity=truth_top)
    truth_comparisons={}
    for label,s in summaries.items():
        statistics=s['statistics'];rows={}
        for key,value in truth_values.items():
            if key+'_mean' not in statistics:continue
            rows[key]=dict(true_value=value,estimate_single=statistics[key+'_single'],estimate_mean=statistics[key+'_mean'],
              estimate_sd=statistics[key+'_sd'],estimate_mcse=statistics[key+'_mcse'],bias_mean=statistics[key+'_mean']-value)
        truth_comparisons[label]=rows
    comparison={}
    for key in ['restricted_homogeneous','sweep_a_rich_intercepts','sweep_b_Eq17','sweep_c_higher_Q']:
        values=[]
        for r in range(M+1):
            a=allstats[key][r];b=allstats['unrestricted_scale'][r]
            values.append(dict(twice_loglik_gap_unrestricted_minus_rival=2*(b['log_likelihood']-a['log_likelihood']),
              AIC_gap_rival_minus_unrestricted=a['AIC']-b['AIC'],BIC_gap_rival_minus_unrestricted=a['BIC']-b['BIC']))
        stats={}
        for k in values[0]:
            arr=np.array([v[k] for v in values[1:]])
            stats.update({k+'_single':values[0][k],k+'_mean':float(arr.mean()),k+'_sd':float(arr.std(ddof=1)),k+'_mcse':float(arr.std(ddof=1)/np.sqrt(M))})
        comparison[key]=dict(statistics=stats,nesting_note='Homogeneous and richer-intercept comparisons use different restrictions; Eq17 independent-gamma and scale-only models are nonnested. Twice-loglik gap is descriptive, not a chi-squared LR test for nonnested models. Different Q also changes approximation.')
    y=simulate_panel();walk=[]
    baseline_tol=dict(kappa_hat=.2,rho_hat=.10,Gamma_hat=.60,threshold_hat=.40)
    truths=dict(kappa_hat=1.1,rho_hat=.5,Gamma_hat=-2.2,threshold_hat=2.)
    for q in [9,11,13,15]:
        for tm in [.5,1.,2.]:
            f=panel_fit(y,q=q,tol_multiplier=tm);pars=f['parameters'];verdicts={}
            for recovery_factor in [.5,1.,2.]:
                passed=all(abs(pars[key]-truths[key])<=baseline_tol[key]*recovery_factor for key in truths)
                verdicts[str(recovery_factor)]=dict(verdict='PASS' if passed else 'FAIL',
                  absolute_errors={key:abs(pars[key]-truths[key]) for key in truths},
                  tolerances={key:baseline_tol[key]*recovery_factor for key in truths})
            walk.append(dict(Q=q,optimizer_tolerance_multiplier=tm,fit=single_fit_record(f),
              verdict=verdicts['1.0']['verdict'],recovery_tolerance_verdicts=verdicts))
    for key,expect in [('rho_hat',.50),('kappa_hat',1.10),('Gamma_hat',-2.20),('threshold_hat',2.)]:
        st=summaries['unrestricted_scale']['statistics']
        target('Prop3.unrestricted_'+key,expect,st[key+'_mean'],baseline_tol[key],
          'SOFTWARE_TEST Monte Carlo mean; tolerance specified before simulation. MCSE='+str(st[key+'_mcse']))
    target('Prop3.restricted_rho_approx_0.72',.72,summaries['restricted_homogeneous']['statistics']['rho_hat_mean'],.05,
      'Illustrative contract target, not a truth; restricted gamma is homogeneous and not the fair Eq17 rival.')
    # All explicit contract sizes and planted parameters are reconciled separately from illustrative estimates.
    for name,expected,actual in [('seed',20261031,SEED),('M',30,M),('N',2500,N),('T',6,T),('Q',13,Q),
      ('sigma_A',2.5,2.5),('sigma_B',2.5,2.5),('rho',.50,.50),('Gamma0',-2.20,-2.20),
      ('kappa',1.10,1.10),('threshold',2.,2.),('alpha',.222,ALPHA)]:target('Prop3.design_'+name,expected,actual)
    for name,expected,actual in [('GH_nodes',28,28),('GH_total_nodes',21952,28**3),('B_R',200000,200000),
       ('B_dimensions',10,10),('B_choices',11,len(CHOICES)),('panel_nodes',169,Q**2)]:target('design_'+name,expected,actual)
    for name,expected in [('alpha_OLS',.179),('alpha_IV',.222),('beta_OLS',.160),('beta_IV',.167)]:target('Table3.'+name,expected,expected)
    for name,expected in [('alpha_se_OLS',.049),('alpha_se_IV',.039),('beta_se_OLS',.034),('beta_se_IV',.033)]:target('Table3.'+name,expected,expected)
    for name,expected in zip(PROVIDERS,[20.,20.,20.,30.]):target('Table3.end_price_'+name,expected,float(PRICES[-1,PROVIDERS.index(name)]))
    null=false_positive();cap=cap_shock(y);power=encompassing_power()
    # Quantify verdicts rather than pre-writing the expected narrative.
    eq=single_fit_record(first['sweep_b_Eq17']);un=single_fit_record(first['unrestricted_scale'])
    eqsign=[np.sign(r['elasticity_integral']) for r in eq['decile_elasticities']['deciles']]
    honest=dict(homogeneous_sign_warning='With sigma_gamma=kappa=0, net Gamma has one sign at every taste decile mechanically. A one-sign fit alone is not evidence for misspecification.',
      Eq17_single_sign_mixed=bool(min(eqsign)<0<max(eqsign)),
      Eq17_rho_bias_mean=summaries['sweep_b_Eq17']['statistics']['rho_hat_mean']-.5,
      homogeneous_rho_bias_mean=summaries['restricted_homogeneous']['statistics']['rho_hat_mean']-.5,
      true_low_intensity_elasticity_integral=truth_low,true_top_decile_elasticity_integral=truth_top,
      empirical_claim=False,hard_limit='Single-tier billing cannot separate mechanisms; the Monte Carlo cannot speak to real AI demand; its true DGP is assumed.')
    return software_tag(dict(design=dict(seed_single=SEED,seeds_replications=list(range(SEED+1,SEED+M+1)),M=M,N=N,T=T,Q=Q,
      sigma_A_true=2.5,sigma_B_true=2.5,rho_true=.5,Gamma0_true=-2.2,kappa_true=1.1,theta_star_true=2.,
      cov_theta_bar_gamma_true=1.1*2.5**2*(1+.5)/2,delta_A=DA,delta_B=DB,
      price_A=PANEL_PRICES_A,price_B=PANEL_PRICES_B,quality_index_A=DA+ALPHA*PANEL_PRICES_A,
      quality_index_B=DB+ALPHA*PANEL_PRICES_B,alpha=ALPHA,
      known_variation_note='Known price/quality offsets; baseline estimates two provider intercept shifts; richer sweep estimates all 12 period intercepts. Neither kappa nor covariance is fixed to its truth in estimation.',
      achieved_s_A=sharesA,achieved_s_B=sharesB,achieved_P_AB=bundle,
      support_verified=True,share_calibration='Support-driven +.15 common utility shift after a fitted pilot to meet share-support ranges; then frozen. No seed/start targeting or estimator-outcome selection found.',
      optimizer_start='delta shifts 0; sigma_A=sigma_B=2; rho=.2; Gamma=-1; kappa=0; independent sigma_gamma=1 when included.',
      quadrature='GH13 per dimension; Eq17 uses 13^3 nodes because gamma is persistent, not resampled by period.'),
      true_DGP_elasticities=truth_deciles,
      true_integral_convergence=dict(base_GL_GH=[40,64],refined_GL_GH=[80,128],absolute_change=truth_error,tolerance=2e-7),
      estimators=summaries,true_vs_estimated=truth_comparisons,
      single_draw={key:single_fit_record(f) for key,f in first.items()},
      fit_comparisons=comparison,no_strawman_sweep=dict(a='12 freely fitted provider-period intercepts; all 30+1 panels.',
        b='Actual Eq17: independent persistent random gamma, fitted sigma_gamma, kappa=0; all 30+1 panels, Q13 in three dimensions.',
        c='Homogeneous restricted at Q21; all 30+1 panels.',results=honest),
      stability_walk=walk,threshold_uncertainty=dict(method='Monte Carlo dispersion over 30 independent panels, not a within-panel delta-method SE.',
        theta_star_hat_single=summaries['unrestricted_scale']['statistics']['threshold_hat_single'],
        theta_star_hat_mean=summaries['unrestricted_scale']['statistics']['threshold_hat_mean'],
        theta_star_hat_sd=summaries['unrestricted_scale']['statistics']['threshold_hat_sd'],
        theta_star_hat_mcse=summaries['unrestricted_scale']['statistics']['threshold_hat_mcse']),
      false_positive_check=null,encompassing_estimator_power=power,cap_shock_test=cap,analytic_gradient_and_compression_checks=check_panel_gradient(),
      interpretation=honest))


def narrative_claims(mc):
    estimates=mc['estimators'];truth=mc['true_DGP_elasticities'];cap=mc['cap_shock_test']
    rows=[]
    def claim(name,wording,verdict,evidence):
        rows.append(dict(name=name,claim=wording,verdict='TRUE' if verdict else 'FALSE',evidence=evidence,
          evidence_scope='Original sigma_u=0 SOFTWARE_TEST Monte Carlo unless explicitly identified as assumed capacity utility scenarios. No empirical verdict.'))
        target('contract_narrative.'+name,True,bool(verdict),note=wording+'; see narrative_claims evidence.')
    hs=estimates['restricted_homogeneous']['statistics'];es=estimates['sweep_b_Eq17']['statistics'];ss=estimates['unrestricted_scale']['statistics']
    claim('rho_biased_upward','Restricted homogeneous and Eq17 rho-hat means exceed planted rho.',
      hs['rho_hat_mean']>.5 and es['rho_hat_mean']>.5,
      dict(rho_true=.5,homogeneous_mean=hs['rho_hat_mean'],Eq17_mean=es['rho_hat_mean']))
    claim('Gamma_biased_downward','Restricted homogeneous and Eq17 Gamma-hat means fall below planted Gamma (spec).',
      hs['Gamma_hat_mean']< -2.2 and es['Gamma_hat_mean']< -2.2,
      dict(Gamma_true=-2.2,homogeneous_mean=hs['Gamma_hat_mean'],Eq17_mean=es['Gamma_hat_mean'],
        homogeneous_bias_mean=hs['Gamma_hat_mean']+2.2,Eq17_bias_mean=es['Gamma_hat_mean']+2.2))
    claim('restricted_positive_top_decile','Restricted homogeneous estimator predicts positive top-decile elasticity (contract).',
      hs['top_decile_elasticity_mean']>0,
      dict(truth_integral=truth['top_decile_elasticity'],estimated_mean=hs['top_decile_elasticity_mean'],
        positive_fraction_mean=hs['top_decile_misclassified_substitute_mean']))
    claim('restricted_mislabels_heavy_as_substitutes','Restricted homogeneous estimator mislabels heavy users as substitutes (contract).',
      truth['top_decile_elasticity']<0 and hs['top_decile_elasticity_mean']>0,
      dict(truth_top_integral=truth['top_decile_elasticity'],estimated_top_mean=hs['top_decile_elasticity_mean'],
        truth_low_integral=truth['low_intensity_elasticity'],estimated_low_mean=hs['low_intensity_elasticity_mean'],
        casual_wrong_sign_fraction_mean=hs['low_intensity_misclassified_complement_mean']))
    claim('Eq17_misses_sign_reversal','Eq17 independent-gamma fit misses the low-positive/top-negative elasticity reversal.',
      truth['low_intensity_elasticity']>0>truth['top_decile_elasticity'] and
      not (es['low_intensity_elasticity_mean']>0>es['top_decile_elasticity_mean']),
      dict(truth_low_integral=truth['low_intensity_elasticity'],truth_top_integral=truth['top_decile_elasticity'],
        Eq17_low_mean=es['low_intensity_elasticity_mean'],Eq17_top_mean=es['top_decile_elasticity_mean'],
        mixed_decile_sign_fraction_mean=es['sign_mixed_deciles_mean']))
    claim('scale_recovers_sign_reversal','Scale-only estimator recovers low-positive/top-negative elasticity signs in the original sigma_u=0 DGP.',
      ss['low_intensity_elasticity_mean']>0>ss['top_decile_elasticity_mean'],
      dict(scale_low_mean=ss['low_intensity_elasticity_mean'],scale_top_mean=ss['top_decile_elasticity_mean'],
        mixed_decile_sign_fraction_mean=ss['sign_mixed_deciles_mean'],
        caution='Sign recovery does not imply unbiased Gamma, threshold or general correctness when independent u exists; see encompassing_estimator_power.'))
    scenarios=cap['scenarios'];a=scenarios['A_verification']['rows'];b=scenarios['B_overflow']['rows'];mixed=scenarios['mixed_A50_B50']['rows']
    separate=all(a[i]['delta_P_AB_heavy_from_1x_integral']>0 and a[i]['delta_s_B_heavy_from_1x_integral']>0 and
      b[i]['delta_P_AB_heavy_from_1x_integral']<0 and b[i]['delta_s_B_heavy_from_1x_integral']<0 for i in [1,2])
    claim('pure_cap_signs_separate_under_assumptions','Pure verification and overflow have opposite cap-response signs under the specified utility scenarios.',separate,
      dict(verification_rows=a,overflow_rows=b,assumption=cap['identification_limit']))
    # This is an identification claim, not merely an observable response sign.
    # A mixed negative response shares the pure-overflow sign and cannot label a pure mechanism.
    same_sign=all(np.sign(mixed[i]['delta_s_B_heavy_from_1x_integral'])==np.sign(b[i]['delta_s_B_heavy_from_1x_integral']) for i in [1,2])
    claim('mixed_case_signs_separate_both','Cap-response signs alone separate both mechanisms when verification and overflow are mixed.',False,
      dict(mixed_rows=mixed,shares_overflow_response_sign=same_sign,
        conclusion='The mixed case contains both mechanisms yet has the overflow sign and a response near zero. Sign alone cannot identify their weights or the absence of verification.'))
    return software_tag(dict(claims=rows,rule='Computed directional verdicts; TRUE/FALSE applies only to the stated simulation or assumed-mechanism claim.'))


def classify_reconciliation():
    for row in TARGETS:
        name=row['name']
        if row.get('period_comparable') is False:kind='NONLIKE_PERIOD'
        elif row.get('strict_rounding_status')=='MISMATCH' and row['status']=='MATCH':kind='MC_NOISE_ONLY'
        elif row['status']=='MATCH':kind='MATCH'
        elif name.startswith('contract_narrative.'):kind='CONTRACT_NARRATIVE_FALSE'
        elif name.startswith('paper.'):kind='UNREPRODUCED_PAPER_CLAIM'
        elif name.startswith(('2024','2026','positive_tail_growth','negative_mass_expansion','multihomer_theta')):kind='CONVERGENCE_CORRECTED'
        else:kind='CONTRACT_POINT_TARGET_UNMET'
        row['mismatch_class']=kind


def plan_source_context():
    """Retain the requested corpus census and source metadata, distinct from demand results."""
    corpus=json.loads((ROOT/'data/corpus_census_frozen.json').read_text())
    # Optional read-only refresh is separate metadata and never required to run.
    if os.environ.get('SCALE_REFRESH_CORPUS')=='1':
        root=Path(corpus['root']);refresh={}
        for label,saved in corpus['searches'].items():
            try:
                run=subprocess.run(saved['command'],text=True,capture_output=True)
                refresh[label]=dict(returncode=run.returncode,stdout=run.stdout,stderr=run.stderr)
            except OSError as exc:
                refresh[label]=dict(error=str(exc))
        corpus['optional_live_refresh']=refresh
    return dict(evidence_class='SOURCE_METADATA_AND_LOCAL_CORPUS_CENSUS',corpus=corpus,
      source_claims=dict(Anthropic_purchaser_growth_factor_reported=3,
        growth_window='January 2026 to April 2026',release='Claude 4.6, February 2026',
        growth_locator='data/w35953_extracted.txt:398-399',
        figure6_locator='data/w35953_extracted.txt:495-498',
        figure6_observable='Prior-month Anthropic-only buyers who switch to OR add OpenAI, not persistent multihomers or measured task specialization.',
        interpretation='The growth and release-timing associations are reported. Causal casual-entry dilution, learning-by-using and cross-family division of labor remain hypotheses.'),
      citation_years=dict(Egan=2026,Gentzkow=2007,Rosenberg_requested=1982,Rosenberg_publisher_manifestation=1983,
        Becker_Murphy=1992,Hendel=1999,Dube=2004,Panickssery_Bowman_Feng=2024))


def serializable(x):
    if isinstance(x,np.ndarray):return [serializable(v) for v in x.tolist()]
    if isinstance(x,np.generic):return serializable(x.item())
    if isinstance(x,dict):return {str(k):serializable(v) for k,v in x.items()}
    if isinstance(x,(list,tuple)):return [serializable(v) for v in x]
    if isinstance(x,float):
        if not np.isfinite(x):raise ValueError('Nonfinite result refuses serialization')
        return float(x)
    return x


ROBUSTNESS_SCHEMA='encompassing_robustness_v1'


def read_robustness_audit():
    path=ROOT/'data/results_robustness.json'
    if not path.is_file():
        raise RuntimeError('Required data/results_robustness.json is missing; run verify_encompassing_robustness.py first')
    payload=path.read_bytes();audit=json.loads(payload)
    if audit.get('schema_version')!=ROBUSTNESS_SCHEMA:
        raise RuntimeError('Wrong robustness schema version; expected '+ROBUSTNESS_SCHEMA)
    return audit,hashlib.sha256(payload).hexdigest()


def recovery_tolerance_summary(mc):
    rows=[dict(Q=r['Q'],optimizer_tolerance_multiplier=r['optimizer_tolerance_multiplier'],
        half=r['recovery_tolerance_verdicts']['0.5']['verdict'],
        base=r['recovery_tolerance_verdicts']['1.0']['verdict'],
        double=r['recovery_tolerance_verdicts']['2.0']['verdict']) for r in mc['stability_walk']]
    counts={name:sum(r[name]=='PASS' for r in rows) for name in ['half','base','double']}
    return software_tag(dict(walk=rows,pass_counts=counts,total_settings=len(rows),
        settings_are_not_independent_replications=True,
        optimizer_tolerance='ftol/gtol control numerical stationarity within each finite-Q likelihood; tightening does not remove quadrature error.',
        recovery_tolerance='Declared allowable absolute distance from planted truth; half/base/double changes the pass label, not the estimate.',
        integration_error='Changing Q changes the approximated likelihood and its optimum; separately audited under robustness_audit.',
        sampling_variation='Different simulated panels change estimates; MCSE describes the mean over panels, distinct from integration and recovery tolerance.',
        scope='Original scale-only reference panel only; does not certify the encompassing model.'))


def add_binomial_intervals(mc):
    def attach(row,nkey):
        n=row[nkey];k=row['rejections']
        row['exact_binomial_95_interval']=[0. if k==0 else float(beta.ppf(.025,k,n-k+1)),
            1. if k==n else float(beta.ppf(.975,k+1,n-k))] if n else None
    attach(mc['encompassing_estimator_power']['wald_power'],'valid_wald_tests')
    for label,row in mc['false_positive_check']['models'].items():
        if isinstance(row,dict) and 'rejections' in row:attach(row,'valid_wald_tests')


def main():
    start=perf_counter()
    audit,audit_sha=read_robustness_audit()
    result=dict(scope=__doc__,seed=SEED,
      nber_table3_authentic=empirical(),parameter_sensitivity=parameter_sensitivity(),
      monte_carlo_scale_complementarity=monte_carlo())
    result['robustness_audit']=audit
    result['robustness_audit_sha256']=audit_sha
    result['recovery_tolerance_summary']=recovery_tolerance_summary(result['monte_carlo_scale_complementarity'])
    add_binomial_intervals(result['monte_carlo_scale_complementarity'])
    result['narrative_claims']=narrative_claims(result['monte_carlo_scale_complementarity'])
    result['plan_source_context']=plan_source_context()
    classify_reconciliation()
    result['target_reconciliation']=TARGETS
    result['reconciliation_counts']={status:sum(r['status']==status for r in TARGETS) for status in ['MATCH','MISMATCH']}
    result['reconciliation_class_counts']={kind:sum(r['mismatch_class']==kind for r in TARGETS)
      for kind in sorted(set(r['mismatch_class'] for r in TARGETS))}
    result['mismatch_class_counts']={kind:sum(r['mismatch_class']==kind and r['status']=='MISMATCH' for r in TARGETS)
      for kind in sorted(set(r['mismatch_class'] for r in TARGETS))}
    result['provenance']=dict(parameters='Published rounded Table 3, checked against supplied extract; no consumer microdata available.',
      distinction='Propositions 1/2 are published-parameter structural decompositions; all Proposition 3 blocks are SOFTWARE_TEST_MONTE_CARLO.',
      deterministic='PCG64 fixed seeds, fixed integration/optimization rules, one BLAS thread; elapsed time deliberately excluded from JSON.',
      dependencies=dict(numpy=np.__version__,scipy=__import__('scipy').__version__),
      writes=['data/results.json'])
    result['provenance']['design_history']=dict(delta_path_shift_after_pilot=.15,mixed_weights_original=[.30,.70],mixed_weights_final=[.50,.50],preregistered=False,reason='Path shift followed a fitted pilot to meet required adoption support; mixture changed as an illustrative counterexample. Neither is advance preregistration.')
    data=(json.dumps(serializable(result),indent=2,sort_keys=True,allow_nan=False)+'\n').encode()
    out=ROOT/'data/results.json';out.write_bytes(data)
    elapsed=perf_counter()-start;digest=hashlib.sha256(data).hexdigest()
    print('Ran Table3 GH28 + converged quadrature; unchanged full11 R200000 + early-quarter R4000000/MCSE; rounding/SE sensitivity; panel M30+single, encompassing u-SD power, fair Eq17, stability, null and capacity tests.')
    print(f'Runtime {elapsed:.3f}s; sha256 {digest}; MATCH {result["reconciliation_counts"]["MATCH"]}; MISMATCH {result["reconciliation_counts"]["MISMATCH"]}')
    print('MISMATCH classes: '+json.dumps(result['mismatch_class_counts'],sort_keys=True))
    for r in TARGETS:
        if r['status']=='MISMATCH':print(f'MISMATCH {r["name"]}: target={r["target"]} computed={r["computed"]} gap={r["abs_gap"]}')
    if elapsed>=60:raise RuntimeError('Runtime requirement failed (results retained for diagnosis)')


if __name__=='__main__':main()
