"""Dataset-specific empirical questions, transformations and specifications."""
from __future__ import annotations

DESIGNS = {}

def register(pid, *, question, construction, definitions, labels, groups, rows,
             filter, terms, covs, scale, scale_note, restriction, restriction_note,
             restricted_description, weight, weight_note, weight_kind,
             handoff, params=None, panel=False, time_series=False, hac=(0,0,0),
             indicators=None, story1='', story2='', interpretation=''):
    DESIGNS[pid] = locals().copy()

register('P01',
 question='How does corporate investment vary with firm valuation and installed capital within the historical firm panel?',
 construction='''raw = raw.sort_values(["firm", "year"], kind="mergesort").reset_index(drop=True)
d["y"] = raw["invest"] / 1000
d["x_main"] = raw["value"] / 1000
d["x_alt"] = d["x_main"].clip(upper=d["x_main"].quantile(.95))
d["z"] = raw["capital"] / 1000
d["clock"] = raw["year"]
d["q"] = raw["year"] - {origin}
d["entity"] = raw["firm"]
d["size"] = raw["capital"]
d["spare"] = raw.groupby("firm", sort=True)["invest"].shift(1) / 1000
d["raw_response"] = raw["invest"]''',
 definitions='Investment uses invest divided by {money}, as do value for Firm valuation and capital for Installed equipment; the common unit is a thousand packaged constant-price dollars. Calendar position retains year, and Elapsed time subtracts {origin} from year. Firm identity preserves firm. A capped valuation clips the upper tail of value at the full-sample {cap} quantile before the same monetary conversion. Previous investment is the preceding observation of invest within firm, on the same monetary scale. Capital exposure preserves capital without conversion.',
 labels={'x_main':'Firm valuation','z':'Installed equipment','q':'Elapsed time','spare':'Previous investment'},
 groups=[('g_a','d["entity"].eq("General Motors")','General Motors records'),('g_b','d["z"] > d["z"].median()','Above-median capital records'),('g_c','d["y"] > d["y"].median()','Above-median investment records')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1937,'allows an initial capital-history window before comparing investment plans','Calendar position'),
 terms=[['x_main','z'],['x_main','z','q','@entity'],['x_main','z','q','@entity']],covs=['nonrobust','cluster','cluster'],
 scale=10,scale_note='Firm valuation is divided by {scale}, so its slope describes ten units of the reported valuation measure',
 restriction='current["clock"] >= 1946',restriction_note='calendar position at or after {post}',restricted_description='postwar firm-year',
 weight='current["size"]',weight_note='equipment exposure, giving larger installed operations more influence',weight_kind='equipment exposure',
 handoff=('upper-tail-capped market valuation','uncapped market valuation'),params={'origin':1935,'money':1000,'cap':.95,'post':1946},panel=True,indicators={'entity':'Firm'},
 interpretation='Investment and valuation share a constant-price monetary basis. The valuation slope therefore describes an investment difference associated with a larger stock-market assessment, conditional on the plant already installed. The capital coefficient instead compares productive capacity at a given valuation. Firm indicators absorb persistent differences in the scale and investment practices of the named companies; their coefficients are relative to the alphabetically first firm.')

register('P02',
 question='How are outpatient physician visits associated with coinsurance and recorded health burden?',
 construction='''raw = raw.sort_values(list(raw.columns), kind="mergesort").reset_index(drop=True)
d["y"] = raw["mdvis"]
d["x_main"] = np.expm1(raw["lncoins"]) / 100
d["x_alt"] = raw["lncoins"]
d["z"] = raw["disea"] / 10
d["q"] = raw["physlm"]
d["u"] = raw["idp"]
d["v"] = raw["lpi"]
d["r"] = raw["hlthf"] + raw["hlthp"]
d["spare"] = raw["fmde"]
d["raw_response"] = raw["mdvis"]''',
 definitions='Physician visits retains mdvis as a visit count. Coinsurance rate reverses lncoins with the exponential minus one and divides by {percent} to obtain a fraction; the logged coinsurance companion keeps lncoins. Chronic burden divides disea by {burden} so that the slope can describe a broader difference in the packaged disease measure. Physical limitation retains physlm; Deductible plan retains idp. Participation incentive keeps lpi on its documented logarithmic basis. Fair or poor health sums hlthf and hlthp, whose categories are exclusive. Expenditure limit retains fmde for describing the contract mix.',
 labels={'x_main':'Coinsurance rate','z':'Chronic burden','q':'Physical limitation','u':'Deductible plan','v':'Participation incentive','r':'Fair or poor health','spare':'Expenditure limit'},
 groups=[('g_a','d["q"].eq(1)','Physical-limitation records'),('g_b','d["u"].eq(1)','Deductible-plan records'),('g_c','d["r"].eq(1)','Fair-or-poor-health records')],
 rows=['raw_response:full','y:retained','x_main:full','x_main:retained','z:retained','q:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('y','<=',30,'focuses on routine outpatient use rather than the most intensive visit histories','Physician visits'),
 terms=[['x_main','z'],['x_main','z','q','u','v','r'],['x_main','z','u','v','r']],covs=['HC0','HC1','HC3'],
 scale=10,scale_note='Coinsurance rate is divided by {scale}; multiplying that coefficient by a change in the reported rate divided by the same constant gives the fitted visit difference',
 restriction='current["q"] == 0',restriction_note='records without a physical limitation',restricted_description='unrestricted-physical-function',
 weight='1 / (1 + 10 * current["z"])',weight_note='inverse one plus the recorded disease measure, an analytic precision proxy that reduces the influence of high-burden visit histories',weight_kind='inverse disease burden',
 handoff=('logged contract coinsurance','recovered coinsurance fraction'),params={'percent':100,'burden':10},
 interpretation='Because the outcome is a count, a slope is a difference in fitted visits rather than an odds ratio. Coinsurance describes the contract faced by a participant, while Chronic burden measures a different margin: expected demand for care. Deductible plan and Participation incentive help separate the coinsurance gradient from other observed contract features. Fair or poor health compares those categories with the remaining self-reports, after the other included terms are held fixed.')

register('P03',
 question='Does quarterly consumption growth track disposable-income growth after allowing for labor-market conditions and short-run persistence?',
 construction='''raw = raw.sort_values(["year", "quarter"], kind="mergesort").reset_index(drop=True)
d["y"] = 100 * np.log(raw["realcons"]).diff()
d["x_main"] = 100 * np.log(raw["realdpi"] / raw["pop"]).diff()
d["x_alt"] = 100 * np.log(raw["realdpi"]).diff()
d["z"] = raw["unemp"]
d["q"] = d["y"].shift(1)
d["u"] = raw["realint"]
d["v"] = raw["infl"]
d["clock"] = raw["year"]
d["size"] = raw["pop"]
d["spare"] = raw["realinv"] / 1000
d["raw_response"] = raw["realcons"]''',
 definitions='Consumption growth is {percent} times the first difference of the natural logarithm of realcons. Disposable income applies that growth calculation to realdpi divided by pop; a total-income companion applies it to realdpi alone. Unemployment retains unemp, and Lagged consumption growth shifts the constructed growth series by one quarter. Real short rate preserves realint and Inflation preserves infl. Calendar position keeps year; Population exposure keeps pop. Investment level divides realinv by {money}. The consumption level in the first summary row retains realcons in its packaged billions of chained dollars. The growth measures are quarterly logarithmic percentage changes, without annualization.',
 labels={'x_main':'Disposable income','z':'Unemployment','q':'Lagged consumption growth','u':'Real short rate','v':'Inflation','spare':'Investment level'},
 groups=[('g_a','d["z"] >= 7','High-unemployment quarters'),('g_b','d["y"] < 0','Consumption-contraction quarters'),('g_c','d["u"] < 0','Negative-real-rate quarters')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','v:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1960,'starts with a complete calendar year after initializing the growth history','Calendar position'),
 terms=[['x_main','z'],['x_main','z','q','u','v'],['x_main','z','q','u']],covs=['HC1','HAC','HAC'],hac=(0,4,8),
 scale=10,scale_note='Disposable income enters divided by {scale}, expressing its slope for a ten-unit movement in the constructed income-growth measure',
 restriction='current["clock"] >= 1984',restriction_note='calendar position at or after {post}',restricted_description='later macroeconomic period',
 weight='current["size"]',weight_note='population exposure, so quarters representing more people receive greater analytic weight',weight_kind='population exposure',
 handoff=('total disposable-income growth','per-person disposable-income growth'),params={'percent':100,'money':1000,'post':1984},time_series=True,
 interpretation='The dependent variable is quarterly consumption growth in approximate percentage points. Its income slope compares growth rates rather than long-run expenditure levels. Unemployment is a level control, so its coefficient describes how the growth association varies with labor-market slack. Lagged consumption growth allows persistence that an income-only regression would assign to contemporaneous variables. Real short rate and Inflation distinguish financing conditions from price growth; their coefficients are conditional short-run associations.')

register('P04',
 question='How does television-news viewing vary across age, education, resources and partisan attachment in the election survey?',
 construction='''raw = raw.sort_values(list(raw.columns), kind="mergesort").reset_index(drop=True)
d["y"] = raw["TVnews"]
d["x_main"] = raw["age"]
d["x_alt"] = raw["age"].clip(upper=raw["age"].quantile(.95))
d["z"] = raw["educ"]
d["q"] = raw["income"]
d["u"] = (raw["PID"] - 3).abs()
d["v"] = raw["logpopul"]
d["spare"] = (raw["DoleLR"] - raw["ClinLR"]).abs()
d["raw_response"] = raw["TVnews"]''',
 definitions='News viewing retains TVnews as viewing occasions per week. Respondent maturity keeps age in years, with a capped-age companion clipped at the full-sample {cap} quantile. Education category retains educ, and Household resources retains income as the ordered survey category, without pretending that adjacent categories are equal dollar increments. Partisan attachment is the absolute distance of PID from the independent midpoint {midpoint}. Locality size preserves logpopul on its packaged logarithmic basis. Candidate distance is the absolute gap between DoleLR and ClinLR, providing a descriptive measure of perceived ideological separation.',
 labels={'x_main':'Respondent maturity','z':'Education category','q':'Household resources','u':'Partisan attachment','v':'Locality size','spare':'Candidate distance'},
 groups=[('g_a','d["z"] >= 5','College-or-higher respondents'),('g_b','d["y"] == 7','Daily-news respondents'),('g_c','d["u"] >= 2','Strongly-aligned respondents')],
 rows=['raw_response:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('x_main','>=',21,'keeps respondents beyond the youngest transition into the adult electorate','Respondent maturity'),
 terms=[['x_main','z'],['x_main','z','q','u','v'],['x_main','z','q','u']],covs=['HC1','HC2','HC3'],
 scale=10,scale_note='Respondent maturity is divided by {scale}, giving a slope per decade of life',
 restriction='current["x_main"] >= 65',restriction_note='Respondent maturity at or above {older}',restricted_description='older-electorate',
 weight='1 / current["x_main"]',weight_note='inverse age, an analytic rule limiting the influence of the oldest survey respondents',weight_kind='inverse maturity',
 handoff=('upper-tail-capped age','recorded age'),params={'cap':.95,'midpoint':3,'older':65},
 interpretation='News viewing is measured in occasions per week, so the age slope is a viewing-frequency difference across a decade of life. Education category and Household resources are ordinal gradients, not returns to a year of school or to an additional dollar. Partisan attachment measures distance from the independent category regardless of partisan direction. A positive attachment coefficient would therefore indicate more frequent news viewing among more strongly aligned respondents, conditional on the other included characteristics.')

register('P05',
 question='How do travel cost and journey time relate to the choice of a transport alternative within observed choice sets?',
 construction='''raw = raw.sort_values(["individual", "mode"], kind="mergesort").reset_index(drop=True)
d["y"] = raw["choice"]
d["x_main"] = raw["invc"]
d["x_alt"] = raw["gc"]
d["z"] = raw["invt"] / 60
d["q"] = raw["ttme"] / 60
d["u"] = raw["hinc"] * raw["mode"].eq(4)
d["entity"] = raw["individual"].astype(int).astype(str)
d["mode_key"] = raw["mode"].astype(int).astype(str)
d["size"] = raw["psize"]
d["support"] = raw["hinc"]
d["spare"] = raw["psize"] * raw["mode"].eq(1)
d["raw_response"] = raw["choice"]''',
 definitions='Chosen alternative keeps the binary choice field. Journey cost preserves invc in dollars; its generalized-cost companion keeps gc, which also values travel time. In-vehicle time divides invt by {minutes} to obtain hours, and Terminal wait makes the same conversion from ttme. Car resources multiplies hinc by an indicator that mode equals the car code {car}. Household support keeps hinc in thousands of dollars, and Party size keeps psize. Choice-set identity retains individual as a category; Transport category similarly retains mode. Air-party exposure multiplies psize by an indicator for the air code {air}.',
 labels={'x_main':'Journey cost','z':'In-vehicle time','q':'Terminal wait','u':'Car resources','spare':'Air-party exposure'},
 groups=[('g_a','d["mode_key"].eq("4")','Car alternatives'),('g_b','d["mode_key"].eq("1")','Air alternatives'),('g_c','d["y"].eq(1)','Chosen alternatives')],
 rows=['raw_response:full','y:retained','x_main:full','x_main:retained','z:retained','q:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('support','>',2,'excludes the lowest-resource choice set while preserving all alternatives for every remaining traveler','Household support'),
 terms=[['x_main','z'],['x_main','z','q','u','@mode_key'],['x_main','z','q','@mode_key']],covs=['nonrobust','cluster','cluster'],
 scale=10,scale_note='Journey cost is divided by {scale}, so its coefficient describes a ten-dollar cost contrast',
 restriction='current["support"] >= 30',restriction_note='Household support at or above {resources}',restricted_description='higher-resource travel-choice',
 weight='current["size"]',weight_note='Party size, emphasizing alternatives associated with larger traveling groups',weight_kind='party size',
 handoff=('generalized journey cost','out-of-pocket journey cost'),params={'minutes':60,'car':4,'air':1,'resources':30},panel=True,indicators={'mode_key':'Transport category'},
 interpretation='These are linear probability models: each slope is a difference in the fitted probability that a listed alternative is selected. Journey cost and In-vehicle time describe different burdens. Terminal wait separates access time from time spent traveling. Transport-category indicators allow persistent preference differences across modes, while Car resources permits household resources to be associated specifically with car choice. Repeated alternatives share a traveler and cannot be treated as independent choices for inference in the extended fits.')

register('P06',
 question='How does prescription spending vary with resources, chronic conditions and insurance among older survey participants?',
 construction='''raw = raw.sort_values(list(raw.columns), kind="mergesort").reset_index(drop=True)
d["y"] = np.log(raw["drugexp"])
d["x_main"] = np.log(raw["income"].where(raw["income"] > 0))
d["x_alt"] = d["x_main"].clip(upper=d["x_main"].quantile(.95))
d["z"] = raw["totchr"]
d["q"] = raw["private"]
d["u"] = raw["age"]
d["v"] = raw["educyr"]
d["r"] = raw["female"]
d["spare"] = raw["ssiratio"]
d["raw_response"] = raw["drugexp"]''',
 definitions='Prescription spending is the natural logarithm of drugexp. Household resources is the natural logarithm of positive income; nonpositive income is marked missing before the logarithm. A capped-resources companion clips that log measure at its full-sample {cap} quantile. Chronic conditions keeps totchr, Private coverage keeps private, Participant maturity keeps age, Schooling keeps educyr, and Female indicator keeps female. SSI share preserves ssiratio for describing the composition of resources. The package supplies an expense measure and an income measure without a currency-unit statement in its module description, so the log construction does not attach an invented currency denomination.',
 labels={'x_main':'Household resources','z':'Chronic conditions','q':'Private coverage','u':'Participant maturity','v':'Schooling','r':'Female indicator','spare':'SSI share'},
 groups=[('g_a','d["q"].eq(1)','Privately-covered participants'),('g_b','d["z"] >= 3','Multiple-condition participants'),('g_c','d["r"].eq(1)','Female participants')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('u','<=',85,'concentrates on the routinely represented older-age range rather than the oldest tail','Participant maturity'),
 terms=[['x_main','z'],['x_main','z','q','u','v','r'],['x_main','z','q','u','r']],covs=['HC1','HC0','HC2'],
 scale=2,scale_note='Household resources is divided by {scale}, making its slope correspond to two log units of the resource measure',
 restriction='current["u"] <= 80',restriction_note='Participant maturity at or below {younger}',restricted_description='younger-senior',
 weight='1 / (1 + current["z"])',weight_note='inverse one plus Chronic conditions, an analytic precision proxy reducing the influence of medically complex spending histories',weight_kind='inverse chronic conditions',
 handoff=('upper-tail-capped log resources','uncapped log resources'),params={'cap':.95,'younger':80},
 interpretation='The outcome is logged prescription expense, so differences in fitted values describe proportional spending differences. Chronic conditions adds a condition-count contrast, whereas Private coverage compares participants with and without that coverage. Participant maturity remains a separate gradient within this older population. The resource coefficient should be interpreted after accounting for its stated regressor constant; it does not describe an extra currency unit. Schooling and Female indicator address observed composition without asserting that insurance or resources are exogenous.')

register('P07',
 question='How does quarterly real-money growth covary with real-income growth and the opportunity cost of holding deposits?',
 construction='''raw = raw.sort_index()
d["y"] = 100 * raw["lrm"].diff()
d["x_main"] = 100 * raw["lry"].diff()
d["x_alt"] = 100 * (raw["lry"] + raw["lpy"]).diff()
d["z"] = 100 * (raw["ibo"] - raw["ide"])
d["q"] = d["y"].shift(1)
d["u"] = 100 * raw["ibo"].diff()
d["clock"] = raw.index.year
d["tick"] = np.arange(len(raw), dtype=float)
d["spare"] = raw["lpy"].diff() * 100
d["raw_response"] = raw["lrm"]''',
 definitions='Money growth is {percent} times the first difference of lrm, the packaged log of real money. Income growth uses the same difference of lry. Its nominal-income companion differences the sum of lry and lpy before multiplying by {percent}. Rate spread is {percent} times ibo minus ide; Bond-rate change differences ibo and applies that multiplier. Lagged money growth shifts Money growth by one quarter. Price growth differences lpy and multiplies by {percent}. Calendar position uses the year of the dated index, and Quarterly position numbers the chronologically ordered observations from zero. The untransformed response summary keeps lrm.',
 labels={'x_main':'Income growth','z':'Rate spread','q':'Lagged money growth','u':'Bond-rate change','spare':'Price growth'},
 groups=[('g_a','d["y"] < 0','Money-contraction quarters'),('g_b','d["z"] > d["z"].median()','Above-median-spread quarters'),('g_c','d["spare"] > d["spare"].median()','Above-median-price-growth quarters')],
 rows=['raw_response:full','y:retained','x_main:full','x_main:retained','z:retained','q:retained','u:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1975,'begins with the first full calendar year after initializing differenced money dynamics','Calendar position'),
 terms=[['x_main','z'],['x_main','z','q','u'],['x_main','z','q','u']],covs=['HC1','HAC','HAC'],hac=(0,4,2),
 scale=10,scale_note='Income growth is divided by {scale}; the displayed income slope describes ten units of that growth measure',
 restriction='current["clock"] >= 1980',restriction_note='calendar position at or after {post}',restricted_description='later Danish monetary-period',
 weight='np.exp2((current["tick"] - current["tick"].max()) / 20)',weight_note='quarterly recency with a half-life of {half} quarters, emphasizing the later monetary environment',weight_kind='quarterly recency',
 handoff=('nominal-income growth','real-income growth'),params={'percent':100,'post':1980,'half':20},time_series=True,
 interpretation='Money growth and Income growth are quarterly log changes multiplied by a hundred. Rate spread measures the return forgone by holding deposits rather than bonds, while Bond-rate change captures a short-run movement in the bond return itself. Lagged money growth allows partial persistence in monetary adjustment. These regressions concern short-run comovement; they do not estimate a cointegrating vector or settle the long-run demand for money.')

register('P08',
 question='Is strike duration systematically related to favorable or unfavorable industrial-production surprises?',
 construction='''raw = raw.sort_values(list(raw.columns), kind="mergesort").reset_index(drop=True)
d["y"] = np.log(raw["duration"])
d["x_main"] = raw["iprod"] * 100
d["x_alt"] = d["x_main"].clip(d["x_main"].quantile(.10), d["x_main"].quantile(.90))
d["z"] = d["x_main"] ** 2
d["q"] = d["x_main"] ** 3
d["u"] = (d["x_main"] > 0).astype(int)
d["support"] = raw["duration"]
d["spare"] = raw["duration"] / 7
d["raw_response"] = raw["duration"]''',
 definitions='Strike duration takes the natural logarithm of duration, whose raw unit is days. Production surprise multiplies iprod by {percent} to express the packaged surprise in percentage-point form. A capped-surprise companion clips that measure at the full-sample {lower} and {upper} quantiles. Surprise curvature squares Production surprise, Surprise cubic raises it to the third power, and Favorable surprise indicates a value strictly above zero. Duration support retains raw duration; Duration weeks divides it by {week}. These transformations preserve the distinction between the signed economic surprise and the necessarily positive length of a dispute.',
 labels={'x_main':'Production surprise','z':'Surprise curvature','q':'Surprise cubic','u':'Favorable surprise','spare':'Duration weeks'},
 groups=[('g_a','d["u"].eq(1)','Favorable-surprise disputes'),('g_b','d["support"] <= 14','Short disputes'),('g_c','d["support"] >= 60','Long disputes')],
 rows=['raw_response:full','y:retained','x_main:full','x_main:retained','z:retained','q:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('support','>=',2,'separates sustained disputes from single-day stoppages','Duration support'),
 terms=[['x_main','z'],['x_main','z','q','u'],['x_main','z','q','u']],covs=['HC0','HC3','HC1'],
 scale=10,scale_note='Production surprise is divided by {scale}; this is a ten-percentage-point linear component alongside the separately entered curvature terms',
 restriction='current["support"] <= 90',restriction_note='disputes lasting at most {length} days',restricted_description='within-quarter-duration',
 weight='1 / (1 + current["x_main"] ** 2)',weight_note='inverse one plus squared Production surprise, an analytic precision rule tempering extreme macroeconomic support points',weight_kind='inverse squared surprise',
 handoff=('tail-capped production surprise','recorded production surprise'),params={'percent':100,'lower':.10,'upper':.90,'week':7,'length':90},
 interpretation='The dependent variable is log days, making a fitted duration difference proportional rather than additive in calendar days. With polynomial terms present, the linear Production surprise coefficient is only part of the association: the marginal slope also depends on Surprise curvature and Surprise cubic. Favorable surprise permits a level difference across the sign boundary. The within-quarter fit asks whether the same descriptive shape is visible among shorter disputes, rather than estimating the effect of ending a strike earlier.')

register('P09',
 question='How does the shape of the household food-expenditure relationship vary across the resource distribution?',
 construction='''raw = raw.sort_values(list(raw.columns), kind="mergesort").reset_index(drop=True)
d["y"] = np.log(raw["foodexp"])
center = np.log(raw["income"]).mean()
d["x_main"] = np.log(raw["income"]) - center
d["x_alt"] = np.log(raw["income"].clip(upper=raw["income"].quantile(.95))) - center
d["z"] = d["x_main"] ** 2
d["q"] = d["x_main"] ** 3
d["u"] = d["x_main"] ** 4
d["size"] = raw["income"]
d["spare"] = raw["foodexp"] / raw["income"]
d["raw_response"] = raw["foodexp"]''',
 definitions='Food expenditure is the natural logarithm of foodexp in annual Belgian francs. Household resources takes the natural logarithm of income and subtracts its complete-frame mean, making zero a central household on the logarithmic scale. A capped-resources companion applies the same centering after capping income at the full-sample {cap} quantile. Resource curvature, Resource cubic and Resource quartic are the second, third and fourth powers of centered Household resources. Resource support preserves income in annual Belgian francs. Food budget share divides foodexp by income. The raw expenditure summary keeps foodexp before logarithms.',
 labels={'x_main':'Household resources','z':'Resource curvature','q':'Resource cubic','u':'Resource quartic','spare':'Food budget share'},
 groups=[('g_a','d["size"] < d["size"].median()','Below-median-resource households'),('g_b','d["spare"] > d["spare"].median()','Above-median-food-share households'),('g_c','d["y"] > d["y"].median()','Above-median-food-spending households')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('size','>=','quantile:.01','excludes the bottom resource percentile where the log-polynomial boundary is least supported','Resource support'),
 terms=[['x_main','z'],['x_main','z','q','u'],['x_main','z','q','u']],covs=['HC1','HC3','HC2'],
 scale=2,scale_note='Household resources is divided by {scale}; its linear coefficient is therefore for two centered log units, with higher powers retained on their constructed scales',
 restriction='current["size"] <= current["size"].quantile(.90)',restriction_note='Resource support at or below its retained-sample {quantile} quantile',restricted_description='central-resource-support',
 weight='1 / current["size"]',weight_note='inverse Resource support, an analytic precision proxy reducing the influence of high-resource households',weight_kind='inverse household resources',
 handoff=('upper-tail-capped centered log resources','uncapped centered log resources'),params={'cap':.95,'quantile':.90},
 interpretation='The outcome is annual food spending on a logarithmic scale. The centered resource gradient describes the food-spending association near the middle of the resource distribution, after the displayed regressor constant is accounted for. Resource curvature, Resource cubic and Resource quartic allow that gradient to change as resources move away from the center. These are shape parameters, so none should be read alone as a marginal propensity to spend in francs.')

register('P10',
 question='Does annual fertility change differ with the previous fertility level and recent demographic momentum across countries and areas?',
 construction='''raw = raw.melt(id_vars=["Country Code"], value_vars=[str(y) for y in range(1960, 2012)], var_name="date", value_name="level")
raw["date"] = raw["date"].astype(int)
raw = raw.sort_values(["Country Code", "date"], kind="mergesort").reset_index(drop=True)
d["y"] = raw.groupby("Country Code", sort=True)["level"].diff()
d["x_main"] = raw.groupby("Country Code", sort=True)["level"].shift(1)
d["x_alt"] = d["x_main"].clip(upper=d["x_main"].quantile(.95))
d["z"] = d["y"].groupby(raw["Country Code"], sort=True).shift(1)
d["clock"] = raw["date"]
d["q"] = (raw["date"] >= 1990).astype(int)
d["u"] = d["x_main"] * (raw["date"] - 1960) / 10
d["entity"] = raw["Country Code"]
d["size"] = raw.groupby("Country Code", sort=True)["level"].transform("count")
d["spare"] = raw["level"]
d["raw_response"] = raw["level"]''',
 definitions='The wide year columns from {first} through {last} are reshaped by Country Code into dated country-or-area records. Fertility change differences adjacent level values within each identity; Lagged fertility shifts level by one year. A capped-lag companion clips Lagged fertility at its full-sample {cap} quantile. Previous fertility change shifts the within-identity change by another year. Calendar position keeps the numeric date. Later demographic period indicates dates at or after {period}. Level-time interaction multiplies Lagged fertility by elapsed decades since {first}. Observed exposure counts available fertility levels within each identity; Current fertility preserves level in births per woman.',
 labels={'x_main':'Lagged fertility','clock':'Calendar position','z':'Previous fertility change','q':'Later demographic period','u':'Level-time interaction','spare':'Current fertility'},
 groups=[('g_a','d["x_main"] >= 4','High-prior-fertility records'),('g_b','d["y"] < 0','Fertility-decline records'),('g_c','d["z"] > 0','Previously-rising-fertility records')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','u:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1965,'allows an initial history before comparing annual demographic adjustment','Calendar position'),
 terms=[['x_main','clock'],['x_main','clock','z','q','u'],['x_main','clock','z','u']],covs=['HC1','cluster','cluster'],
 scale=10,scale_note='Calendar position is centered on the retained-sample minimum and divided by {scale}, so its coefficient represents a decade trend',
 restriction='current["clock"] >= 1990',restriction_note='calendar position at or after {period}',restricted_description='later demographic-transition',
 weight='1 / current["size"]',weight_note='inverse observed country exposure, reducing the dominance of identities with longer measured histories',weight_kind='equal country exposure',
 handoff=('upper-tail-capped preceding fertility','recorded preceding fertility'),params={'first':1960,'last':2011,'cap':.95,'period':1990},panel=True,
 interpretation='The dependent variable is an annual change in births per woman. A negative Lagged fertility coefficient describes convergence from a higher preceding level, conditional on the included time terms. Previous fertility change measures momentum rather than the level itself. The interaction allows the association with preceding fertility to evolve over calendar time. Country and area records include heterogeneous demographic systems; the panel coefficients summarize those trajectories and do not identify a policy effect.')

register('P11',
 question='How much monthly sea-surface-temperature persistence remains after separating seasonal conditions and gradual drift?',
 construction='''months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
raw = raw.melt(id_vars="YEAR", value_vars=months, var_name="month", value_name="temperature")
raw["month_number"] = raw["month"].map({m: i + 1 for i, m in enumerate(months)})
raw = raw.sort_values(["YEAR", "month_number"], kind="mergesort").reset_index(drop=True)
d["y"] = raw["temperature"]
anomaly = raw["temperature"] - raw.groupby("month_number", sort=True)["temperature"].transform("mean")
d["x_main"] = anomaly.shift(1)
d["x_alt"] = raw["temperature"].shift(1)
d["z"] = raw["YEAR"] - {origin} + (raw["month_number"] - 1) / 12
d["q"] = anomaly.diff().shift(1)
d["u"] = np.sin(2 * np.pi * raw["month_number"] / 12)
d["v"] = np.cos(2 * np.pi * raw["month_number"] / 12)
d["clock"] = raw["YEAR"]
d["tick"] = np.arange(len(raw), dtype=float)
d["spare"] = raw["temperature"].shift(12)
d["raw_response"] = raw["temperature"]''',
 definitions='Monthly temperature stacks JAN through DEC in calendar order within YEAR. The temperature unit is degrees Celsius. A monthly anomaly subtracts the complete-frame mean for that calendar month; Lagged temperature shifts this anomaly by one month, while its raw-temperature companion shifts the uncentered temperature. Elapsed time is fractional years since {origin}. Previous anomaly change first differences the anomaly and then lags it by one month. Seasonal sine and Seasonal cosine use the month angle with {months} months per turn. Annual temperature history shifts uncentered temperature by {months} months. Calendar position retains YEAR and Monthly position indexes the ordered observations from zero.',
 labels={'x_main':'Lagged temperature','z':'Elapsed time','q':'Previous anomaly change','u':'Seasonal sine','v':'Seasonal cosine','spare':'Annual temperature history'},
 groups=[('g_a','d["x_main"] > 0','Positive-prior-anomaly months'),('g_b','d["q"] > 0','Previously-warming months'),('g_c','d["y"] > d["y"].median()','Above-median-temperature months')],
 rows=['raw_response:full','y:retained','x_main:retained','z:retained','q:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1952,'begins after the annual history and short-run changes have been initialized','Calendar position'),
 terms=[['x_main','z'],['x_main','z','q','u','v'],['x_main','z','q','u','v']],covs=['HC2','HAC','HAC'],hac=(0,12,6),
 scale=10,scale_note='Elapsed time is divided by {scale}, giving a temperature trend per decade',
 restriction='current["clock"] >= 1980',restriction_note='calendar position at or after {post}',restricted_description='later ocean-observation',
 weight='np.exp2((current["tick"] - current["tick"].max()) / 120)',weight_note='monthly recency with a half-life of {half} months, emphasizing recent ocean conditions',weight_kind='monthly recency',
 handoff=('raw preceding temperature','calendar-month-centered preceding temperature'),params={'origin':1950,'months':12,'post':1980,'half':120},time_series=True,
 interpretation='Temperature is the outcome in degrees Celsius. Lagged temperature measures persistence relative to the month-specific conditions represented in the data; Previous anomaly change distinguishes recent warming or cooling from the preceding level. The sine and cosine terms summarize an annual seasonal cycle. Their separate coefficients depend on the calendar origin, so they are best read jointly. The time coefficient is a conditional decade drift within this record, rather than an attribution of temperature change to a physical cause.')

register('P12',
 question='How do short-run atmospheric-concentration changes combine persistence, annual seasonality and gradual acceleration?',
 construction='''raw = raw.sort_index()
d["y"] = raw["co2"].diff()
d["x_main"] = d["y"].shift(1)
d["x_alt"] = d["x_main"].clip(d["x_main"].quantile(.01), d["x_main"].quantile(.99))
phase = (raw.index.dayofyear - 1) / 365.25
d["z"] = np.sin(2 * np.pi * phase)
d["q"] = np.cos(2 * np.pi * phase)
d["u"] = (raw.index - raw.index.min()).days / 365.25
d["clock"] = raw.index.year
d["tick"] = (raw.index - raw.index.min()).days / 7
d["spare"] = raw["co2"].diff(52)
d["raw_response"] = raw["co2"]''',
 definitions='Concentration change is the first weekly difference of co2, whose level is parts per million by volume. Previous change shifts that difference by one week; a capped-change companion clips the lag at complete-frame quantiles {lower} and {upper}. Annual sine and Annual cosine use day-of-year phase with {days} days per year. Elapsed time converts days since the first dated observation to years using the same denominator. Calendar position keeps the index year and Weekly position converts elapsed days into weeks of {week} days. Annual concentration change differences co2 over {annual} weekly positions. Missing levels and any dependent lagged or differenced measurements remain missing rather than being interpolated.',
 labels={'x_main':'Previous change','z':'Annual sine','q':'Annual cosine','u':'Elapsed time','spare':'Annual concentration change'},
 groups=[('g_a','d["y"] < 0','Concentration-decline weeks'),('g_b','d["x_main"] > 0','Previously-increasing weeks'),('g_c','d["spare"] > d["spare"].median()','Above-median-annual-change weeks')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1960,'uses complete calendar coverage after the initial annual comparison becomes available','Calendar position'),
 terms=[['x_main','z'],['x_main','z','q','u'],['x_main','z','q','u']],covs=['HC0','HAC','HAC'],hac=(0,13,26),
 scale=10,scale_note='Elapsed time is divided by {scale}, so its coefficient describes a decade difference in weekly concentration change',
 restriction='current["clock"] >= 1980',restriction_note='calendar position at or after {post}',restricted_description='later atmospheric-record',
 weight='np.exp2((current["tick"] - current["tick"].max()) / 520)',weight_note='weekly recency with a half-life of {half} weeks, allowing the recent growth regime more influence',weight_kind='weekly recency',
 handoff=('tail-capped previous concentration change','uncapped previous concentration change'),params={'lower':.01,'upper':.99,'days':365.25,'week':7,'annual':52,'post':1980,'half':520},time_series=True,
 interpretation='The outcome is a weekly concentration increment in parts per million by volume. Previous change measures short-run persistence in that increment, rather than persistence in the much larger concentration level. Annual sine and Annual cosine allow the direction and amplitude of the seasonal increment to vary together. Elapsed time tests whether average weekly increments differ across decades after those seasonal terms. A positive drift would describe acceleration within the fitted record, without identifying its sources.')

register('P13',
 question='How persistent is annual solar activity once several preceding years and a slow trend are included?',
 construction='''raw = raw.sort_values("YEAR", kind="mergesort").reset_index(drop=True)
d["y"] = np.log1p(raw["SUNACTIVITY"])
d["x_main"] = d["y"].shift(1)
d["x_alt"] = np.log1p(raw["SUNACTIVITY"].clip(upper=raw["SUNACTIVITY"].quantile(.95))).shift(1)
d["z"] = d["y"].shift(2)
d["q"] = d["y"].shift(3)
d["u"] = raw["YEAR"] - {origin}
d["v"] = d["y"].shift(4)
d["clock"] = raw["YEAR"]
d["tick"] = raw["YEAR"] - {origin}
d["spare"] = raw["SUNACTIVITY"].diff()
d["raw_response"] = raw["SUNACTIVITY"]''',
 definitions='Solar activity is the natural logarithm of one plus SUNACTIVITY, retaining zero-activity years without a special deletion. Previous activity, Second activity lag, Third activity lag and Fourth activity lag shift that transformed series by the stated annual distances. A capped-activity companion first caps SUNACTIVITY at its complete-frame {cap} quantile, then applies the same logarithm and preceding-year shift. Elapsed time subtracts {origin} from YEAR; Calendar position keeps YEAR. Annual activity change differences raw SUNACTIVITY, whereas the first summary row retains its original count. Chronological annual position equals elapsed time for this uninterrupted series.',
 labels={'x_main':'Previous activity','z':'Second activity lag','q':'Third activity lag','u':'Elapsed time','v':'Fourth activity lag','spare':'Annual activity change'},
 groups=[('g_a','d["spare"] > 0','Rising-activity years'),('g_b','d["raw_response"] == 0','Zero-activity years'),('g_c','d["y"] > d["y"].median()','Above-median-activity years')],
 rows=['raw_response:full','y:retained','x_main:retained','z:retained','q:retained','v:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1710,'starts beyond the initialization decade so the dynamic comparison uses a settled history window','Calendar position'),
 terms=[['x_main','z'],['x_main','z','q','u','v'],['x_main','z','q','u','v']],covs=['HC2','HAC','HAC'],hac=(0,11,5),
 scale=100,scale_note='Elapsed time is divided by {scale}, giving a century trend alongside annual activity lags',
 restriction='current["clock"] >= 1850',restriction_note='calendar position at or after {post}',restricted_description='later solar-observation',
 weight='np.exp2((current["tick"] - current["tick"].max()) / 100)',weight_note='annual recency with a half-life of {half} years, emphasizing the later observational record',weight_kind='annual recency',
 handoff=('upper-tail-capped previous activity','uncapped previous activity'),params={'origin':1700,'cap':.95,'post':1850,'half':100},time_series=True,
 interpretation='The response is log one plus the annual sunspot count. Each lag coefficient measures the partial association with a preceding activity level while the other included years are held fixed. Alternating signs can describe the ascent and descent of a cycle; a single lag is not a complete persistence measure. The century trend concerns residual long-run drift after the dynamic terms, and should not be read as a deterministic model of the solar cycle.')

register('P14',
 question='How does annual river inflow persistence compare across an early and a later historical level regime?',
 construction='''raw = raw.sort_values("year", kind="mergesort").reset_index(drop=True)
d["y"] = raw["volume"] / 10
d["x_main"] = d["y"].shift(1)
d["x_alt"] = d["y"].clip(d["y"].quantile(.05), d["y"].quantile(.95)).shift(1)
d["z"] = raw["year"] - {origin}
d["q"] = (raw["year"] >= {breakpoint}).astype(int)
d["u"] = d["y"].shift(2)
d["clock"] = raw["year"]
d["tick"] = raw["year"] - {origin}
d["spare"] = d["y"].diff()
d["raw_response"] = raw["volume"]''',
 definitions='River inflow divides volume by {volume_scale}, converting the packaged hundred-million cubic meters into billions of cubic meters. Lagged inflow shifts this level by one year; its capped companion first clips inflow at quantiles {lower} and {upper} and then shifts by one year. Second inflow lag shifts the uncapped level by two years. Elapsed time subtracts {origin} from year. Later level period indicates year at or after {breakpoint}; it marks a historical comparison boundary rather than an attributed intervention. Calendar position preserves year and Annual position equals elapsed time. Inflow change differences the constructed inflow level.',
 labels={'x_main':'Lagged inflow','z':'Elapsed time','q':'Later level period','u':'Second inflow lag','spare':'Inflow change'},
 groups=[('g_a','d["y"] > d["y"].median()','Above-median-inflow years'),('g_b','d["spare"] < 0','Falling-inflow years'),('g_c','d["x_main"] > d["x_main"].median()','High-prior-inflow years')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1875,'leaves an initial river-history window before estimating persistence','Calendar position'),
 terms=[['x_main','q'],['x_main','q','z','u'],['x_main','z','u']],covs=['HC1','HAC','HAC'],hac=(0,3,5),
 scale=10,scale_note='Elapsed time is divided by {scale}, making its coefficient a decade gradient in inflow',
 restriction='current["clock"] >= 1900',restriction_note='calendar position at or after {post}',restricted_description='twentieth-century inflow',
 weight='np.exp2((current["tick"] - current["tick"].max()) / 30)',weight_note='annual recency with a half-life of {half} years, giving the later hydrological regime greater influence',weight_kind='annual recency',
 handoff=('tail-capped preceding inflow','uncapped preceding inflow'),params={'volume_scale':10,'lower':.05,'upper':.95,'origin':1871,'breakpoint':1898,'post':1900,'half':30},time_series=True,
 interpretation='Inflow is measured in billions of cubic meters, so the lag slopes compare annual water volumes on the same physical scale. Later level period absorbs a discrete mean difference across the stated historical boundary. Elapsed time allows a gradual gradient beyond that level contrast, while Second inflow lag separates persistence over successive years. In the later-period fit the earlier-period contrast is constant and is omitted, leaving the intercept to represent the fitted level for that restricted history.')

register('P15',
 question='How is subsequent disease progression associated with body mass, pressure and baseline metabolic characteristics?',
 construction='''raw = raw.sort_values(list(raw.columns), kind="mergesort").reset_index(drop=True)
d["y"] = raw["target"]
d["x_main"] = raw["bmi"]
d["x_alt"] = raw["bmi"].clip(upper=raw["bmi"].quantile(.95))
d["z"] = raw["bp"]
d["q"] = raw["age"]
d["u"] = raw["s5"]
d["v"] = raw["s3"]
d["r"] = raw["sex"].eq(2).astype(int)
d["spare"] = raw["s1"]
d["raw_response"] = raw["target"]''',
 definitions='Progression retains target, the quantitative disease-progression measure one year after baseline. Body mass keeps bmi in the unscaled loader output; a capped-mass companion clips bmi at the full-sample {cap} quantile. Blood pressure preserves bp, Participant maturity preserves age, Triglyceride marker preserves s5, and HDL cholesterol preserves s3. The package describes s5 as possibly the log of serum triglycerides, so no additional logarithm is imposed. Sex category is an indicator for sex code {sexcode}, without inferring a category name absent from the package description. Total cholesterol keeps s1. The loader is explicitly requested without its optional standardized feature scaling.',
 labels={'x_main':'Body mass','z':'Blood pressure','q':'Participant maturity','u':'Triglyceride marker','v':'HDL cholesterol','r':'Sex category','spare':'Total cholesterol'},
 groups=[('g_a','d["r"].eq(1)','Second-sex-category patients'),('g_b','d["z"] >= 100','Higher-pressure patients'),('g_c','d["x_main"] >= 30','Higher-body-mass patients')],
 rows=['raw_response:full','y:retained','x_main:full','x_main:retained','z:retained','q:retained','u:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('q','<=',75,'keeps the main adult-age support rather than the sparsely represented oldest tail','Participant maturity'),
 terms=[['x_main','z'],['x_main','z','q','u','v','r'],['x_main','z','q','u','v']],covs=['HC1','HC3','HC2'],
 scale=10,scale_note='Blood pressure is divided by {scale}, so its coefficient describes a ten-unit pressure difference',
 restriction='current["q"] >= 40',restriction_note='Participant maturity at or above {adult}',restricted_description='middle-and-later-adult',
 weight='1 / current["x_main"] ** 2',weight_note='inverse squared Body mass, an analytic precision proxy limiting the influence of high-mass patients',weight_kind='inverse squared body mass',
 handoff=('upper-tail-capped body mass','recorded body mass'),params={'cap':.95,'sexcode':2,'adult':40},
 interpretation='Progression remains in the package outcome units. The body-mass slope compares patients with differing baseline body mass at the same included pressure and metabolic measurements. The pressure slope is stated for a ten-unit contrast. Triglyceride marker and HDL cholesterol allow different components of the metabolic profile to carry separate associations. Because the observations are patient records rather than repeated follow-up trajectories, these estimates describe prediction from baseline characteristics and cannot establish the effect of changing a clinical measure.')

register('C01',
 question='How does annual employment growth move with real output growth, unemployment changes and postwar labor-force composition?',
 construction='''raw = raw.sort_values("YEAR", kind="mergesort").reset_index(drop=True)
d["y"] = 100 * np.log(raw["TOTEMP"]).diff()
d["x_main"] = 100 * np.log(100 * raw["GNP"] / raw["GNPDEFL"]).diff()
d["x_alt"] = 100 * np.log(raw["GNP"]).diff()
d["z"] = raw["UNEMP"].diff() / 1000
d["q"] = raw["ARMED"].diff() / 1000
d["u"] = 100 * np.log(raw["POP"]).diff()
d["clock"] = raw["YEAR"]
d["size"] = raw["POP"]
d["spare"] = raw["GNPDEFL"].diff()
d["raw_response"] = raw["TOTEMP"]''',
 definitions='Employment growth is {percent} times the annual log difference of TOTEMP. Output growth applies that operation to GNP deflated by GNPDEFL with index normalization {percent}; a nominal-output companion differences log GNP directly. Unemployment change differences UNEMP and divides by {count_scale}; Armed-forces change makes the same conversion from ARMED. These changes are expressed in thousands of the packaged count unit, whose absolute population denomination is not specified by the module. Population growth is {percent} times the log difference of POP. Calendar position retains YEAR and Population exposure preserves POP. Deflator change differences GNPDEFL, while the raw employment summary keeps TOTEMP.',
 labels={'x_main':'Output growth','z':'Unemployment change','q':'Armed-forces change','u':'Population growth','spare':'Deflator change'},
 groups=[('g_a','d["y"] < 0','Employment-contraction years'),('g_b','d["z"] > 0','Rising-unemployment years'),('g_c','d["q"] > 0','Military-expansion years')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1949,'starts beyond the first annual growth comparison in the postwar record','Calendar position'),
 terms=[['x_main','z'],['x_main','z','q','u'],['x_main','z','q','u']],covs=['HC1','HAC','HAC'],hac=(0,1,2),
 scale=10,scale_note='Output growth is divided by {scale}, giving its slope for ten units of the constructed annual growth measure',
 restriction='current["clock"] >= 1951',restriction_note='calendar position at or after {post}',restricted_description='later postwar-growth',
 weight='current["size"]',weight_note='Population exposure, giving larger observed populations greater analytic influence',weight_kind='population exposure',
 handoff=('nominal-output growth','deflated-output growth'),params={'percent':100,'count_scale':1000,'post':1951},time_series=True,
 interpretation='Employment growth is an annual log change multiplied by a hundred. Output growth is likewise a change rather than a trending level, reducing the dominance of common postwar expansion. Unemployment change and Armed-forces change describe different movements in the allocation of people, while Population growth captures variation in the population base. The short annual record leaves few residual degrees of freedom once all these components are included, so coefficient magnitude and uncertainty deserve more attention than the fit statistic alone.')

register('C02',
 question='How does ammonia loss vary with operating intensity, cooling temperature and acid conditions in the plant runs?',
 construction='''raw = raw.sort_values(list(raw.columns), kind="mergesort").reset_index(drop=True)
d["y"] = raw["STACKLOSS"] / 10
d["x_main"] = raw["AIRFLOW"]
d["x_alt"] = raw["AIRFLOW"].clip(raw["AIRFLOW"].quantile(.25), raw["AIRFLOW"].quantile(.75))
d["z"] = raw["WATERTEMP"]
d["q"] = raw["ACIDCONC"]
d["u"] = (raw["AIRFLOW"] - raw["AIRFLOW"].mean()) * (raw["WATERTEMP"] - raw["WATERTEMP"].mean())
d["spare"] = raw["AIRFLOW"] ** 2
d["raw_response"] = raw["STACKLOSS"]''',
 definitions='Ammonia loss divides STACKLOSS by {loss_scale}, reversing its documented multiplier to recover the percentage of input ammonia escaping the absorption column. Operating intensity preserves AIRFLOW. Its capped-intensity companion clips AIRFLOW to the complete-frame interquartile endpoints, quantiles {lower} and {upper}. Cooling temperature keeps WATERTEMP and Acid condition keeps ACIDCONC on its packaged code. Operating-temperature interaction multiplies the deviations of AIRFLOW and WATERTEMP from their complete-frame means. Squared intensity squares AIRFLOW for a descriptive support summary. No time index is supplied, so no chronological lag is manufactured from the order of plant runs.',
 labels={'x_main':'Operating intensity','z':'Cooling temperature','q':'Acid condition','u':'Operating-temperature interaction','spare':'Squared intensity'},
 groups=[('g_a','d["z"] >= 24','Warm-cooling runs'),('g_b','d["x_main"] >= 70','High-intensity runs'),('g_c','d["y"] > d["y"].median()','Above-median-loss runs')],
 rows=['raw_response:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','spare:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('q','>=',80,'focuses on the ordinary acid-condition range rather than the most dilute recorded runs','Acid condition'),
 terms=[['x_main','z'],['x_main','z','q','u'],['x_main','z','q','u']],covs=['HC1','HC3','HC2'],
 scale=10,scale_note='Operating intensity is divided by {scale}, making its main slope a ten-unit operating-rate contrast',
 restriction='current["x_main"] <= 62',restriction_note='Operating intensity at or below {operating}',restricted_description='ordinary-throughput plant-run',
 weight='1 / current["x_main"] ** 2',weight_note='inverse squared Operating intensity, a precision proxy for errors whose scale rises with throughput',weight_kind='inverse squared throughput',
 handoff=('interquartile-capped operating intensity','recorded operating intensity'),params={'loss_scale':10,'lower':.25,'upper':.75,'operating':62},
 interpretation='Ammonia loss is a percentage of the ammonia entering the plant. The Operating intensity coefficient describes a ten-unit operating-rate contrast at the centering point of the interaction. Cooling temperature has its own main association, and the interaction allows its slope to vary with intensity. Acid condition adjusts for the coded acid environment rather than representing an independently manipulated treatment. The restricted fit concentrates on ordinary throughput, where the interaction is supported by a narrower but operationally relevant range of runs.')

register('C03',
 question='How does monthly industrial-turnover growth combine recent momentum, annual recurrence and seasonal timing?',
 construction='''raw = raw.sort_index()
level = raw.iloc[:, 0]
d["y"] = 100 * np.log(level).diff()
d["x_main"] = d["y"].shift(1)
seasonal_growth = d["y"].groupby(raw.index.month, sort=True).transform("mean")
d["x_alt"] = (d["y"] - seasonal_growth).shift(1)
d["z"] = d["y"].shift(12)
d["q"] = np.sin(2 * np.pi * raw.index.month / 12)
d["u"] = np.cos(2 * np.pi * raw.index.month / 12)
d["v"] = (raw.index.year - {origin}) + (raw.index.month - 1) / 12
d["clock"] = raw.index.year
d["tick"] = (raw.index.year - {origin}) * 12 + raw.index.month - 1
d["spare"] = 100 * np.log(level).diff(12)
d["raw_response"] = level''',
 definitions='Turnover growth is {percent} times the monthly log difference of the sole packaged turnover-index column STS.M.I7.W.TOVT.NS0016.4.000. That index is working-day adjusted and not seasonally adjusted. Previous turnover growth lags the constructed growth by one month; a seasonal companion first removes each calendar month\'s complete-frame average growth and then lags it. Annual growth lag shifts monthly growth by {months} observations. Seasonal sine and Seasonal cosine use calendar-month angles. Elapsed time counts fractional years since {origin}; Calendar position retains the index year and Monthly position counts months since that origin. Annual turnover growth differences log index levels over {months} months and multiplies by {percent}.',
 labels={'x_main':'Previous turnover growth','z':'Annual growth lag','q':'Seasonal sine','u':'Seasonal cosine','v':'Elapsed time','spare':'Annual turnover growth'},
 groups=[('g_a','d["y"] < 0','Turnover-contraction months'),('g_b','d["z"] < 0','Negative-annual-lag months'),('g_c','d["spare"] > d["spare"].median()','Above-median-annual-growth months')],
 rows=['raw_response:full','y:full','y:retained','x_main:retained','z:retained','q:retained','u:retained','v:retained','g_a:retained','g_b:retained','g_c:retained'],
 filter=('clock','>=',1997,'starts with complete calendar coverage after the annual growth lag is initialized','Calendar position'),
 terms=[['x_main','z'],['x_main','z','q','u','v'],['x_main','z','q','u','v']],covs=['HC1','HAC','HAC'],hac=(0,12,6),
 scale=10,scale_note='Elapsed time is divided by {scale}, giving a decade gradient in monthly turnover growth',
 restriction='current["clock"] >= 2000',restriction_note='calendar position at or after {post}',restricted_description='later industrial-turnover',
 weight='np.exp2((current["tick"] - current["tick"].max()) / 60)',weight_note='monthly recency with a half-life of {half} months, emphasizing the recent industrial environment',weight_kind='monthly recency',
 handoff=('calendar-month-centered previous growth','recorded previous growth'),params={'percent':100,'months':12,'origin':1995,'post':2000,'half':60},time_series=True,
 interpretation='The response is monthly turnover growth in approximate percentage points. Previous turnover growth captures immediate momentum or reversal, while Annual growth lag compares the same growth measure a year earlier. The seasonal harmonics describe calendar timing left in the working-day-adjusted index. Elapsed time describes a slow change in mean growth after those dynamics. The coefficients concern aggregate turnover in the packaged coverage and should not be interpreted as the behavior of an individual producer.')

STORIES = {
'P01': (
'''Corporate investment is observed repeatedly for named firms, which makes the firm-year the relevant descriptive unit. The question is whether companies with greater market valuation and more installed equipment also report greater investment, and whether that pattern survives comparisons within the panel. A company can contribute many observations without becoming many independent companies. The descriptive distribution therefore mixes variation in company size with movement over time inside a company.

The constant-price accounting basis makes the monetary series comparable within this extract, but it does not make their distributions symmetric. Large companies can account for much of the mean while a typical company-year remains considerably smaller. Keeping the raw investment row beside its converted counterpart makes that scale visible. The preceding-investment summary adds a direct view of continuity in capital spending, without filling the beginning of any firm's history with an invented observation.

The initial-history restriction leaves a comparable window for the retained firm histories. Missing history is handled within each firm before any pooling. The company, capital and investment groups describe overlapping aspects of the panel: identity, productive scale and current expenditure. They are not intended to divide firms into permanent types. In particular, a company can move above or below the capital and investment medians as its balance sheet and spending evolve.''',
'''The baseline pools valuation and capital slopes. The extended comparison adds elapsed time and company intercept differences, so its valuation coefficient depends less on persistent differences between large and small firms. Its time term summarizes a common drift after those company levels are absorbed. The postwar comparison asks whether the same conditional relationship appears within the later investment environment, with installed capital also determining the relative influence of each observation.

Firm indicators use a reference category and therefore do not consume a separate intercept for every firm in addition to the common intercept. The named contrasts are level differences at the included regressor values; the economic comparison centers on the valuation and capital slopes. Company clustering allows residuals to remain dependent within a firm's history. The number of firms is limited, so that adjustment addresses the structure of the data without making the resulting intervals a precise population statement.'''),
'P02': (
'''Outpatient utilization combines a mass of records with no visits and a smaller set with intensive use. A useful descriptive question is whether the contract's cost sharing aligns with that utilization after measured health needs are considered. The packaged extract contains health and contract characteristics but no identifier that would support reconstruction of a person's repeated history. Each supplied record is therefore kept as a utilization record, and apparent duplicates are not silently deduplicated.

The upper visit boundary defines routine rather than exceptionally intensive outpatient care. It is a support choice about the question being asked, rather than an attempt to turn the visit distribution into a symmetric variable. Zero-visit observations remain informative and are retained. The unlogged outcome also preserves an interpretation in actual visits, which is useful when describing the size of conditional differences.

Health status and plan design describe different dimensions of these records. Physical limitation is a functional marker, while fair or poor self-assessed health is a broader report. The deductible indicator describes the contract rather than the person's condition. Their overlap matters: separate shares should not be added to produce a total. The expenditure-limit summary offers another view of the contracts represented, even though its coding is not interchangeable with a simple monetary ceiling.''',
'''The first fit summarizes cost sharing and chronic burden together. The richer fit adds the observed functional and self-rated health categories along with deductible status and the participation incentive. That progression makes it possible to see how the cost-sharing gradient changes when observable health and other contract features enter the same linear comparison. It does not convert contract enrollment into random assignment.

The final fit concentrates on records without physical limitation. The limitation indicator is constant there and is omitted from its design, while the remaining contract and health terms continue to vary. Its analytic emphasis on lower disease burden is part of the specified sensitivity question. The coefficient and fit blocks report the result under that weighting rather than presenting it as a nationally representative utilization estimate. Because fitted values are linear predictions of counts, an individual fitted value is not constrained to the set of feasible visit counts.'''),
'P03': (
'''Consumption and disposable income both trend strongly in the quarterly macroeconomic record. Comparing their levels would mingle short-run household adjustment with decades of economic expansion. This extract instead follows changes from quarter to quarter and asks whether income growth accompanies consumption growth once labor-market conditions and recent consumption history are described. The observational unit is a dated quarter, not a household.

Population normalization makes income growth refer to the resources available per person. Total income can increase when population expands even if income per person changes less. That distinction motivates retaining a total-income companion in construction while defining the main descriptive measure consistently. The package already reports seasonally adjusted real aggregates, so the construction does not apply another seasonal filter to them.

The common complete-history window excludes quarters whose growth or preceding growth cannot be calculated. The calendar restriction then starts the substantive comparison at a full-year boundary. High unemployment, a consumption contraction and a negative real rate are separate macroeconomic states, and their shares can overlap within the same quarter. The investment-level summary describes a volatile component of aggregate demand without treating it as a household outcome. Changes in its dispersion help locate the consumption analysis in the broader business-cycle setting.''',
'''The parsimonious growth equation pairs income growth with unemployment. The dynamic equation adds the previous consumption increment and separates real financing conditions from inflation. This structure gives short-run inertia somewhere to appear explicitly, rather than forcing the contemporaneous income term to absorb it. The later-period fit omits the separate inflation term while retaining the real short rate, and uses population exposure to emphasize the larger population represented in later quarters.

Serial dependence is plausible at quarterly frequency even after a lag is included. The bandwidth choices therefore refer to actual quarters in chronological order. They are fixed parts of the reported specification and do not select whichever interval happens to be narrowest. A comparison of fit across the equations also changes the conditioning set and, for the final equation, the calendar window and exposure emphasis. Such a comparison describes robustness of the conditional pattern rather than a formal test of a permanent consumption law.'''),
'P04': (
'''Television news is an observable political-information habit in the election survey. The analysis asks how its weekly frequency differs across respondent age and educational attainment, then places that pattern beside household resources and partisan attachment. Respondents report frequency on a bounded schedule, so the raw distribution has interpretable endpoints rather than an unbounded continuous outcome.

The age boundary focuses the question beyond the youngest transition into the adult electorate. It is not a voter-registration rule and does not establish that the remaining respondents voted. All other required characteristics are handled by common complete-record selection. Education and household income are survey categories. Their order carries information, but the distance between adjacent categories should not be mistaken for an equal number of school years or equal cash increments.

The descriptive groups separate educational credentials, daily viewing and strength of partisan alignment. They can overlap because a college-educated respondent may also be a daily viewer with strong party attachment. Candidate distance records perceived ideological separation between the leading candidates, adding context about the political environment each respondent reports. The capped-age companion makes an alternative treatment of the age tail available without changing the meaning of the age concept. None of these summaries establishes whether news exposure precedes political engagement or follows from it.''',
'''Age and education provide the first comparison. The extended specification then includes resource rank, partisan strength and locality size, allowing the age gradient to be assessed among respondents similar on these observed dimensions. The locality measure is useful because the geographic context of information access can vary independently of personal education. Its coefficient does not identify a media-market effect.

The older-electorate fit repeats the central demographic and partisan comparison within a later-life range. Its inverse-age analytic emphasis prevents the oldest respondents from dominating that restricted slope, but it does not reproduce any survey sampling weight. The bounded viewing scale also means that a linear fitted difference is an average frequency contrast, not a claim that every individual can increase viewing by that amount. The coefficient block keeps the ordinal resource and education terms distinct from the decade-based age term so their magnitudes are not compared as though their increments were identical.'''),
'P05': (
'''The travel data list alternatives within a person's choice set. A row describes a possible mode, including a row for a mode that was not chosen. This structure differs from a file with a single realized trip per person: the nonchosen alternatives carry the cost and time comparisons that make the descriptive question possible. All remaining alternatives of an eligible traveler are kept together.

The resource filter excludes the lowest household-resource support point rather than dropping alternatives according to whether they were chosen. This preserves the observed composition of each retained choice set. In-vehicle and terminal time refer to different parts of a journey, and their conversion to hours makes the descriptive scale recognizable without merging them. Out-of-pocket and generalized cost are also distinct: the latter includes a value assigned to time and therefore cannot be silently substituted for a cash expense.

The car, air and chosen-alternative groups describe mode composition and realized selection. Their denominators are alternative records, not distinct travelers. Party size is observed for the traveling group and is repeated across that traveler's alternatives. Air-party exposure offers a descriptive view of how group travel aligns with air options. Sorting by traveler and mode establishes a stable construction order while preserving the fact that rows within the same choice set are linked.''',
'''The baseline associates selection with cash expense and in-vehicle time. The extended design separates terminal waiting and permits persistent differences across transport categories. It also allows the relationship with household resources to differ for car alternatives. Category indicators refer to the first ordered transport category, so the common intercept and mode contrasts together describe the fitted mode levels.

The final comparison concentrates on higher-resource households and emphasizes larger traveling parties. It leaves out the car-resource interaction while retaining the time and category structure, giving a simpler conditional cost comparison within that support. A linear probability fit is convenient for displaying common coefficient and fit statistics, but its predictions are not constrained to sum to one within each choice set. The traveler-clustered intervals in the richer comparisons account for dependence among the alternatives faced by the same person. They do not turn the mode-level slopes into a structural discrete-choice demand model.'''),
'P06': (
'''Prescription expense is highly dispersed among the older participants in this packaged health extract. The question is whether household resources and chronic-condition burden describe that dispersion, and how the observed association changes when insurance and demographic composition are considered. The logarithm emphasizes proportional rather than absolute differences and reduces the influence of exceptionally large expenses in the descriptive scale.

The resource logarithm requires positive recorded income. Records outside that domain do not receive an arbitrary positive replacement. They become incomplete for this construction and leave the common complete-record sample. The subsequent age boundary addresses the main older-adult support while excluding the sparsely represented oldest tail. These are separate reasons for loss of coverage and should not be conflated with an assertion that the original survey population was so restricted.

Private coverage, multiple chronic conditions and the female indicator describe overlapping dimensions of the retained population. The condition threshold identifies medical complexity rather than a diagnosis-specific group. SSI share gives additional context about the composition of household resources, including unusual recorded ratios that are retained for description. Employer size appears elsewhere in the package, but it is not a participant exposure measure for the individual spending question. The summary therefore centers on personal health and resources rather than assigning a household interpretation to an employer attribute.''',
'''The resource and condition terms form a compact description of spending differences. Private coverage, age, schooling and the female indicator then enter jointly, so the extended resource coefficient compares participants with similar observed health and demographic profiles. The condition coefficient is a proportional-spending gradient per additional recorded condition, after the remaining terms are held fixed.

The younger-senior comparison narrows the age support and omits schooling from the extended list. Its analytic emphasis reduces the influence of highly complex medical histories; this makes the question about a differently emphasized spending distribution rather than about the original survey population mean. Logging the outcome does not erase skewness or guarantee constant residual variance, which motivates displaying heteroskedasticity-consistent intervals. In particular, exponentiating a fitted log value would require additional treatment to estimate mean expense. The reported linear fits remain on the log scale and do not claim an unreported retransformation to monetary levels.'''),
'P07': (
'''The Danish quarterly record follows money, income, prices and interest rates through a changing monetary environment. The descriptive issue here is short-run adjustment: whether money growth aligns with income growth and with the opportunity cost of holding deposits. The supplied logarithmic series allow changes to be constructed directly, without attempting to infer an unreported level unit for money or income.

The bond-deposit spread distinguishes the relative return on the competing assets. A change in the bond rate is a different object, because a spread can remain steady while both interest rates move. Real-income growth and its nominal companion likewise reflect different concepts when prices change. Preserving those distinctions matters more than making all the columns appear numerically similar.

Chronology is retained from the quarterly date index. Initial observations without the needed preceding growth are unavailable rather than padded with zero. The first full calendar-year restriction provides a clean beginning after that history is initialized. Money contraction, a wider-than-median spread and higher-than-median price growth describe monetary states that need not coincide. Their counts refer to quarters in the retained record. The price-growth summary adds a view of inflationary conditions while the raw log-money row makes the distinction between a level and a growth measure explicit.''',
'''The first equation combines income growth with the return spread. The expanded equation adds preceding money growth and the change in the bond return. In that equation the spread captures relative asset returns, while the bond-rate-change term describes a contemporaneous disturbance to the return environment. The lag allows previous monetary adjustment to carry forward independently of current income growth.

The later monetary-period fit retains this dynamic structure and gives recent quarters more influence. Its recency rule is transparent and monotone in time; it is not a reconstructed monetary-policy regime probability. The bandwidths in the serial-correlation adjustments are expressed in quarters. With a short quarterly record, changing the window and emphasis can materially change a coefficient even when the equation is unchanged. The resulting contrast is useful as a descriptive sensitivity comparison. It should not be mistaken for a test that the earlier long-run money-income relationship has ceased to exist, because that relationship is not the object estimated here.'''),
'P08': (
'''Strike lengths are positive durations with a long right tail. The packaged production surprise is shared by some disputes and varies in both directions. The empirical question is whether the duration pattern bends as economic conditions improve or deteriorate, rather than whether every additional unit of surprise has the same association throughout the support.

Single-day stoppages are outside the sustained-dispute question. The retained lower boundary removes them while preserving the positive durations needed for the logarithm. Long disputes remain visible in the main descriptive sample. Their presence matters for interpreting the contrast between mean and median duration, even though logging compresses the upper tail in the constructed response.

The production transformations are deterministic functions of the same economic surprise. They do not create independent additional measurements of economic conditions. A sign indicator distinguishes favorable from unfavorable surprises, while the higher powers describe smooth curvature on each side. Duration weeks is provided as an additional descriptive scale for the raw dispute length. Favorable conditions, short disputes and long disputes are overlapping descriptions rather than exhaustive economic types. The file supplies no dispute date or industry identifier for a chronological dependence structure, so stable sorting uses the measured values and no pseudo-time series is inferred from row order.''',
'''The quadratic baseline allows the surprise-duration relationship to bend. The richer curve adds a cubic component and a sign-boundary indicator. The latter permits an average difference between favorable and unfavorable production conditions beyond the smooth polynomial shape. Interpreting the result therefore requires the full curve, rather than treating the linear term as a universal effect.

The duration-restricted comparison asks about disputes ending within roughly a quarter. Because this support is defined by the observed duration, it describes a class of completed disputes and cannot estimate how shortening any given strike would change its determinants. The analytic precision rule reduces the influence of extreme production surprises, which are sparse support points for a curved relationship. Heteroskedasticity-consistent inference is displayed throughout because the dispersion of log duration can differ across the economic-support range. The reported fit statistics summarize the linear regressions on the chosen transformed terms; they are not survival probabilities or a fitted hazard model.'''),
'P09': (
'''Household food spending rises with resources, but a straight line in francs can conceal a changing proportional gradient. This analysis focuses on the shape of the food-expenditure relationship across household resources. The observations are household expenditure records, with both annual food spending and annual income measured in Belgian francs in the package description.

Logarithms place the comparison on a proportional scale. Centering log income around its complete-frame mean gives the curvature terms a useful reference point in the observed resource distribution. It does not change which households have more resources. The higher powers are constructed from that single centered variable, so their descriptive dispersion is a feature of the chosen shape representation rather than evidence of additional independent household attributes.

The bottom resource percentile is removed using an observed nearest-quantile boundary. That small support restriction limits the role of the lowest-resource edge when higher-order curvature is compared, while leaving the broader distribution available for description. Food budget share is a useful separate summary because a household can spend more in francs yet allocate a smaller proportion of its resources to food. The resource, food-share and spending groups overlap for that reason. No household-size field is supplied, so the construction does not invent a per-person expenditure measure or interpret total household resources as individual resources.''',
'''The initial log curve includes a linear gradient and a quadratic departure from it. The extended curve admits cubic and quartic departures so that the relation can flatten or steepen asymmetrically away from the center. The reported linear coefficient is scaled, while the higher powers keep their original construction. This changes how the linear component is read without changing the space of fitted curves.

The central-support fit limits the upper resource tail and gives larger influence to households with fewer resources. That analytic contrast is useful because a small number of affluent households can strongly influence the high-order terms. It does not estimate a representative food-budget schedule for all households. Local derivatives of the entire polynomial, with the regressor constant included, would be needed to calculate an elasticity at a particular resource value. The coefficient table instead reports the underlying shape parameters transparently. Comparisons of individual signs should therefore be tied to the centered polynomial interpretation rather than treated as separate behavioral responses.'''),
'P10': (
'''The fertility file is stored as a wide country-or-area history. Reshaping it makes an annual demographic panel in which the same identity can contribute many consecutive changes. The question concerns demographic convergence and momentum: whether places starting with higher fertility tend to show different subsequent changes, and whether recent change carries forward.

Country codes provide identity rather than a claim that every row represents the same kind of sovereign state. The extract includes areas with different coverage histories, and empty annual entries are not interpolated. A missing year interrupts the adjacent changes needed for a complete dynamic record. The descriptive full sample is therefore the complete constructed history, not every cell in the original wide file.

The starting-period restriction leaves an initial history window before the annual comparisons begin. It keeps the question focused on a common later calendar range while allowing the identities to contribute differing numbers of observed years. Observed exposure describes that history length and does not pretend to measure population. The high-prior-fertility, declining-fertility and previously-rising groups illustrate level, direction and momentum separately. A country can move between these categories over time. The current-level summary provides context for the annual changes, which can look numerically small despite accumulating into substantial demographic shifts over a long history.''',
'''The baseline relates annual fertility change to the preceding level and a calendar gradient. The extended equation adds the previous annual change, a later-period contrast and an interaction between the preceding level and elapsed time. It therefore permits both demographic momentum and an evolving convergence pattern. A single level coefficient cannot summarize that time-varying relationship without also considering the interaction.

The later-transition fit retains the interaction and momentum terms within a narrower calendar window. The period indicator is constant in that window and is omitted. Inverse observed exposure reduces domination by identities with longer measured histories, rather than weighting by population size, which is unavailable in the extract. Country-clustered intervals permit dependence across annual records belonging to the same identity. They do not absorb all country-specific omitted factors, and no country-policy interpretation follows from the pooled slopes. The calendar coefficient is a decade contrast after centering within the retained history, keeping its intercept from referring to an irrelevant calendar zero.'''),
'P11': (
'''The ocean-temperature file places calendar months in separate columns. Recasting those columns as a monthly series restores the actual sequence needed to distinguish immediate persistence from annual seasonality. The descriptive question is whether unusually warm or cool conditions carry into the next month after the ordinary calendar pattern and gradual drift are represented.

Calendar-month centering uses the complete available record to describe typical conditions for each month. It is a retrospective descriptive transformation, not a real-time forecast procedure trained only on earlier temperatures. The raw-temperature companion retains the seasonal level, so the distinction between an anomaly and an absolute temperature remains visible in construction. A preceding anomaly change adds a measure of whether conditions had recently been warming or cooling.

The annual history summary requires a full preceding calendar cycle. The sample begins only after that history is available, and the filter starts at a complete-year boundary beyond initialization. Positive prior anomalies, previously warming conditions and above-median current temperatures describe different features of a month's setting. They may overlap but are not synonymous. The annual-history row helps assess whether the short-run temperature variation sits within a stable seasonal pattern or a changing background. The package's sea-surface observations are treated as a single monthly record, without inventing independent geographical stations from the wide storage format.''',
'''The compact fit includes preceding temperature conditions and elapsed time. The expanded fit adds the prior change and the annual sine-cosine pair, separating persistence from predictable calendar timing. A seasonal harmonic can capture a smooth cycle without assigning a separate coefficient to every month. This is a deliberately small dynamic description of the monthly record.

The later-ocean-record comparison retains the same dynamic and seasonal terms while emphasizing recent months. Its shorter interval and recency emphasis change which temperature episodes dominate the fitted coefficients. The serial-correlation bandwidths refer to ordered monthly observations, and the annual bandwidth in the extended fit covers a complete seasonal cycle. A favorable fit statistic can reflect the strength of that seasonal cycle as well as the anomaly persistence of substantive interest. The reported temperature drift is therefore conditional on the chosen history and harmonics, and should be assessed alongside the lag terms rather than detached as a stand-alone estimate of climate sensitivity.'''),
'P12': (
'''The atmospheric series reports weekly concentration levels over a long span. Concentration itself rises slowly relative to its level, while within-year changes follow a pronounced cycle. The analysis asks how weekly increments combine immediate persistence, seasonal timing and gradual shifts in the average increment. Differencing keeps that short-run question distinct from a regression dominated by the rising level.

Missing weekly levels are left as missing observations. A first difference or lag involving an unavailable level also remains unavailable, and the annual comparison requires the appropriate dated weekly position. This treatment avoids treating an interpolation as a measured concentration. The date index remains ordered before any changes or periodic terms are constructed.

The common-history sample precedes the calendar support restriction. Beginning the retained comparison at a full-year boundary keeps its seasonal coverage intelligible after the early annual-history initialization. Concentration-decline weeks are not evidence that the long-run level is falling: a seasonal decline can coexist with a positive annual change. The previous-increase and above-median-annual-change groups capture different temporal horizons for that reason. The raw-level row and annual-change row preserve those distinctions in the summary table. Tail-capping the preceding increment is available as a genuine alternative treatment of unusually large weekly changes, without changing the physical concentration concept.''',
'''The baseline combines the previous increment with one seasonal component. The extended fit completes the seasonal pair and adds elapsed time, so it can distinguish the phase of the annual cycle from a gradual change in mean weekly growth. The time coefficient refers to the increment equation and thus to a change in the growth process, rather than to the level trend itself.

The later atmospheric-record fit keeps the same terms but emphasizes recent weeks. Both serial-correlation adjustments are specified in weekly observations. Their bandwidths span different portions of the annual cycle and should be read as inference choices attached to the displayed equations. Because incomplete histories are removed, successive retained rows can straddle a missing run; the covariance calculation is consequently an observation-order approximation to weekly dependence. That practical limitation is more relevant here than interpreting tiny coefficient differences as evidence of a new physical mechanism. The seasonal pair and lag should be considered together when assessing the fitted short-run dynamics.'''),
'P13': (
'''Solar activity has pronounced rises and falls, including years with no recorded sunspots. A log-one-plus transformation preserves those quiet years while compressing the most active peaks. The question is how much of the annual pattern can be described by successive preceding years and whether a slow drift remains after that history is considered.

The annual date is supplied explicitly, so preceding observations have a chronological meaning. The construction does not sort by activity or treat the order of the packaged rows as the source of time. Multiple lagged measures describe different distances into the same activity history. Their joint completeness defines the descriptive history window before the starting-decade restriction is applied.

Rising activity, zero activity and above-median activity separate direction from level. A year can be rising from a quiet phase without belonging to the high-level group. The raw annual-change summary records the absolute count movement, complementing the compressed transformed response. The capped previous-activity companion offers a separate representation of extreme peaks, but does not erase the untransformed count summary. The initial decade is left outside the main support so the retained comparison begins after the dynamic history is established. Later coverage may reflect different observation practices, making a later-record comparison useful without asserting that the package supplies a homogeneous measurement technology over the entire span.''',
'''The short dynamic fit starts with the preceding pair of activity levels. The expanded equation adds more distant history and a slow calendar component. Those additional lags permit a richer description of turning points than a single persistence slope would allow. In particular, partial lag coefficients need not all have the same sign when the series moves through recurring rises and declines.

The later-record fit retains that lag structure and gives more influence to more recent annual observations. The recency rule is an analytic emphasis on the observational record, rather than an assumed physical decay of the sunspot process. The serial-correlation bandwidth in the expanded fit is chosen to span an approximate cycle length; the final fit uses a shorter dependence window. Neither choice estimates the length of a cycle from the coefficient table. The century coefficient is a residual calendar component conditional on the dynamic terms, and its uncertainty should be considered before treating it as evidence of a persistent shift in solar activity.'''),
'P14': (
'''Annual Nile discharge combines year-to-year persistence with a visible historical level contrast. The descriptive purpose is to compare those components without attributing the difference to a particular engineering or meteorological event. The observational unit is an annual inflow at the reported location, and the package supplies a physical volume scale rather than a collection of independent river sites.

Converting the volume to billions of cubic meters gives a more readable scale for year-to-year differences. It does not standardize away the contrast between a high-flow and a low-flow year. The preceding and second-preceding levels preserve actual temporal distances. Inflow change adds a direction-and-magnitude summary, while the original volume row keeps the package scale visible for reference.

The early history window is excluded after constructing the lags, so the retained beginning does not depend on inventing initial inflows. High current inflow, falling inflow and high preceding inflow describe different features of hydrological conditions. Their shares can overlap, particularly when a high-flow year is followed by a decline that still leaves the level above the median. The tail-capped preceding-flow companion is an ordinary alternative way to limit extreme-history leverage. The historical period indicator marks a prespecified comparison boundary; its descriptive construction does not by itself provide a counterfactual for the river's level.''',
'''The baseline separates preceding inflow from a historical level contrast. The extended model adds a gradual time gradient and another lag, allowing the discrete period difference to coexist with slower drift and multiyear persistence. This is useful because a lone lag coefficient can otherwise partly absorb a persistent change in mean level.

The twentieth-century fit has no varying earlier-versus-later indicator, so that term is left out. The remaining history terms and decade gradient describe variation within the later regime, with greater influence assigned to recent years. The dependence bandwidths are measured in annual observations and allow residual correlation to extend beyond the explicitly included lags. A large fitted level contrast in the earlier comparison would still be descriptive: the specification has neither an untreated river nor independent information that identifies the cause of the shift. The volume interpretation keeps that distinction clear while allowing the persistence and drift parameters to be read in physically meaningful terms.'''),
'P15': (
'''The diabetes records link baseline patient characteristics to a quantitative progression measure assessed a year later. The question is predictive and descriptive: whether body mass and blood pressure retain an association with progression after other baseline metabolic characteristics and age are considered. There is no treatment assignment or repeated within-patient trajectory in the supplied frame.

The unscaled loader option preserves the recorded feature magnitudes. This is essential for defining a concrete body-mass or pressure contrast instead of interpreting a coefficient on an undocumented normalized input. The upper age boundary keeps the main adult support and removes only the sparse oldest tail. A capped body-mass companion separately records how an upper-tail treatment would change that feature.

Some feature definitions are limited by the package documentation. The triglyceride marker is retained as supplied because its description is tentative about an existing logarithm. The sex field is described by code rather than assigned a biological label that the module does not state. Higher pressure, higher body mass and the second sex category describe overlapping patient characteristics. They do not divide patients into mutually exclusive clinical strata. Total cholesterol supplies useful context for the broader metabolic distribution, while the response remains in its original progression scale. No clinical threshold or treatment recommendation is inferred from these descriptive groups.''',
'''The baseline compares body mass and blood pressure. The extended fit includes age, the triglyceride marker, HDL cholesterol and the sex category so that the body-mass association is assessed within a broader baseline profile. The serum variables represent different measurements and are not interchangeable indicators of a single observed disease severity.

The middle-and-later-adult fit removes the sex-category term while keeping the continuous metabolic profile. Its inverse-squared body-mass emphasis reduces the influence of the largest body-mass values under a transparent analytic precision proxy; it is not a patient sampling probability. Heteroskedasticity-consistent intervals reflect the possibility that progression dispersion differs across observed profiles. They cannot address unrecorded treatment after baseline or selection into the original patient cohort. A high fit statistic would indicate how well these baseline measurements describe this outcome within the extract. It would not establish that reducing any single feature would cause the fitted reduction in progression for an individual patient.'''),
'C01': (
'''The postwar employment file is short and contains strongly trending aggregate levels. This analysis works with annual growth and count changes to ask about employment adjustment alongside output and labor-force composition. A row is a year in the aggregate economy, so the number of observations should not be confused with the number of people represented by the employment or population totals.

The deflator permits an explicit distinction between nominal output expansion and expansion after a price adjustment. Growth in the deflated series is kept separate from its nominal companion. Unemployment and armed-forces changes describe count movements rather than rates, while population growth gives a proportional measure of the changing population base. The package's module does not specify the absolute denomination of its count variables, so the construction states changes relative to packaged count units rather than silently importing a national-accounts unit convention.

The first available growth comparison is left outside the retained calendar support. That restriction makes the start of the question explicit and changes the support only modestly. Employment contraction, rising unemployment and military expansion can coincide, but they describe distinct adjustments. Their counts are useful in such a short history because a small number of unusual years can influence conditional slopes. The deflator-change summary provides context for the difference between real and nominal output growth without treating inflation as an unreported causal instrument.''',
'''The initial growth fit combines output expansion with unemployment change. The extended fit adds changes in armed-forces size and proportional population growth, giving different composition margins their own place in the equation. The common growth scale makes the output-employment association easier to read than a regression on trending levels would be.

The later postwar comparison uses the same conditioning set within a shorter window and emphasizes years representing larger populations. The serial-correlation calculations use annual bandwidths that remain small relative to the record. Their intervals should nevertheless be read with the limited residual degrees of freedom in view. The population exposure rule changes the emphasis of the fit without claiming to correct a known sampling design. Although the growth and difference construction avoids a purely level-trend comparison, it does not remove all joint macroeconomic shocks. The coefficients therefore describe conditional annual comovement rather than an employment multiplier from a controlled output intervention.'''),
'C02': (
'''The plant observations describe operating conditions and ammonia escaping an absorption column. The central question is how loss varies with throughput and cooling, and whether the association changes with the acid environment. Each supplied run is an operating observation. The package does not supply a calendar variable from which a temporal adjustment process could be reconstructed.

Reversing the documented outcome multiplier makes the summary interpretable as a loss percentage. Operating intensity and cooling temperature remain on their supplied scales. Acid condition is kept as its documented code, avoiding an unsupported conversion of a coded concentration into a directly observed percentage. Centering the operating-temperature interaction at complete-frame means provides a reference operating point for discussing a joint effect.

The acid-support restriction excludes the most dilute recorded conditions and focuses the comparison on ordinary operation. It is made before discussing any restricted throughput fit. Warm cooling, high intensity and above-median loss identify overlapping operational states, rather than distinct production technologies. Squared intensity makes the spread of the operating support visible as an additional descriptive summary. The interquartile-capped intensity companion offers a genuine central-support alternative to the recorded operating rate. Because run order has no supplied date meaning, sorting by the measured values makes construction reproducible without pretending that neighboring rows represent adjacent periods of plant adjustment.''',
'''The first fit relates loss to operating rate and cooling temperature. The extended comparison adds the acid-condition code and the centered operating-temperature interaction. That interaction allows the cooling slope to depend on throughput, making a separate main-effect coefficient an incomplete account of the joint operating pattern.

The ordinary-throughput fit focuses on the lower operating range and uses a variance proxy proportional to squared throughput. This provides an explicit analytic precision rule for a setting where an error in a loss measure may scale with plant activity. It is a sensitivity assumption, not an independently measured instrument precision. The robust intervals remain useful because that proxy need not fully describe residual dispersion. In the small set of plant runs, a few combinations of hot cooling and high throughput can strongly influence an interaction. The full fit and restricted fit therefore answer related operating questions, while the fit table makes their different support and residual degrees of freedom visible.'''),
'C03': (
'''The industrial series is a monthly turnover index adjusted for working days but not for ordinary seasonal variation. Its descriptive question concerns growth dynamics: whether recent monthly growth and the same month's growth a year earlier help describe the next observation once calendar timing is represented. A dated monthly aggregate is the unit, rather than an establishment or an individual transaction.

Log changes express growth relative to the index level, so the arbitrary level normalization of an index does not determine the main growth scale. Monthly growth and annual turnover growth describe different horizons. An annual lag of monthly growth is different again: it compares the same short interval at a previous calendar position. These distinctions motivate keeping separate descriptive rows rather than labeling all of them simply as annual change.

Removing the full-record calendar-month mean creates a retrospective seasonally centered companion. It does not claim to reproduce an official seasonal adjustment or a real-time release available at that historical date. The retained calendar support begins after the annual lag history is initialized and at a complete-year boundary. Current contractions, a negative annual lag and above-median annual growth can overlap because short-run reversals occur within longer expansions. The summary table preserves both the raw index and the transformed growth measures so that their markedly different dispersions can be assessed directly.''',
'''The initial equation uses immediate and annual-lag growth together. The expanded equation adds the annual harmonic pair and a slow time gradient, separating smooth seasonal timing from momentum. The sine and cosine coefficients depend on where the calendar angle begins and should be interpreted jointly as a cycle, rather than as unrelated economic mechanisms.

The later industrial-record fit keeps that structure and puts greater emphasis on recent observations. Its serial-correlation bandwidth is shorter than the annual window used in the expanded fit, providing an explicit alternative inference setting within the specified support. The index combines the industrial coverage described by the package; it is not a direct measure of any single firm's sales or productivity. Changes in the lag coefficients across the displayed fits can reflect the calendar restriction and emphasis as well as underlying dynamics. The comparison therefore describes stability of aggregate growth associations, without claiming that a fitted monthly reversal identifies a production shock.''')
}
for pid, (a, b) in STORIES.items():
    DESIGNS[pid]['story1'] = a
    DESIGNS[pid]['story2'] = b

DETAILS = {
'P01': (
'Comparing full and retained monetary summaries helps separate growth of the observed companies from a shift in which company-years are available. The larger investment figures should be read beside the installed-equipment distribution, since a large expenditure need not be unusual for a large firm. Company identity remains categorical even when the numerical summaries are pooled across the panel.',
'An important distinction is between a common valuation slope and the firm-specific levels absorbed by the indicators. The former describes a pooled conditional gradient, while the latter let firms begin from different investment propensities. Capital exposure changes which firm-years dominate the last gradient. The covariance adjustment changes uncertainty around a fitted slope, whereas changing that exposure changes the slope itself. Those two roles are kept explicit in the separate fit rows, allowing a comparison to focus on an economic contrast rather than on an unexplained change in reported significance.'),
'P02': (
'The raw disease field includes fractional values despite its count-oriented package description. The construction preserves those recorded values rather than rounding them into diagnoses. This is useful for reading the chronic-burden summary as the package measure it actually is. Likewise, the participation-incentive field stays on its supplied log scale, avoiding a false impression that its median is a cash payment.',
'The chronic-burden gradient and the health-category contrasts need not tell the same story. The former is a smooth relation with the packaged measure, while the latter describe discrete differences in function and self-assessment. Their joint inclusion lets the visit comparison distinguish these observed dimensions without claiming a complete measure of need. The ordinary linear fit also makes the reported goodness of fit directly comparable across the displayed count equations. Uncertainty in a conditional mean count is distinct from uncertainty about any participant’s future visits, and only the former is represented by the coefficient intervals.'),
'P03': (
'Per-person income growth can differ from total growth even when their distributions look close over a short interval. The paired construction makes that difference an actual data choice rather than a label change. The quarter-based lag is formed before the calendar filter, preserving the preceding observation at the retained beginning instead of treating the boundary as a new economic episode.',
'Income growth and unemployment need not enter with opposite signs because they describe different conditional dimensions of the same quarter. The real-rate term likewise concerns a rate level while the outcome concerns growth. Magnitudes should therefore be interpreted according to the stated increments rather than ranked by their raw numerical size. The consumption lag gives a direct check on whether growth persistence remains after these conditions are included. That descriptive persistence is not a forecast evaluation: no held-out quarter or real-time data vintage is used in the reported regressions.'),
'P04': (
'A survey respondent’s location can be small even when household resources are high, so locality and personal resources remain separate descriptors. The candidate-distance summary also concerns perceptions rather than an external classification of the candidates. Keeping these distinctions visible helps avoid reading a contrast between respondents as a comparison between objectively identical information environments or identical political choices.',
'The partisan term is symmetric around the independent midpoint. It consequently summarizes strength of identification and does not encode a Democratic-to-Republican direction. A positive coefficient can arise from higher viewing at either partisan end, while a directional comparison would require a different specification. The viewing-frequency outcome makes this a behavioral description rather than a model of vote choice. The older-group fit is also a comparison among older respondents themselves; its intercept and slopes should not be used to extrapolate viewing habits back to young adulthood or forward beyond the observed ages.'),
'P05': (
'Because the selected row is only part of a choice set, the share of chosen alternatives is also a useful check on the descriptive denominator. Mode shares answer how the listed options are distributed, while choice shares answer which rows were realized. Neither is a market share over all trips in an external population, whose sampling frame is not reconstructed here.',
'Party exposure has an especially concrete meaning in this setting: a larger group gives its complete set of alternatives greater influence. It does not multiply the binary outcome into a count of independently choosing passengers. The cost slope still describes the selection of a listed mode for the group. The interaction in the extended equation also applies specifically to the car category, so its coefficient cannot be read as a common resource gradient across all modes. These details preserve the choice-set interpretation while keeping the linear comparisons and their fitted differences easy to inspect.'),
'P06': (
'Chronic conditions and reported prescription expense can both be high without private coverage, so their group shares need separate denominators and definitions. The resource summary concerns the positive-income domain required by the logarithm. Its dispersion should therefore be read alongside the raw expense summary, rather than used to infer the distribution of income among participants excluded from that domain.',
'The insurance contrast is conditional on the recorded covariates and may still reflect differences in illness, access or plan selection that are not measured. The analysis uses the coverage indicator as a descriptive control, without presenting it as an instrument or estimating a treatment effect. The female-category coefficient similarly describes a remaining conditional level difference on the log scale. The final comparison can help reveal whether that profile persists inside the younger-senior range, but it combines support and analytic emphasis and therefore cannot isolate which change accounts for any coefficient movement.'),
'P07': (
'The supplied dates establish a quarterly sequence without requiring an invented seasonal date code. Since the price and income series are already logarithms, differencing them avoids repeated exponentiation and keeps proportional movements comparable. The raw log-money summary remains useful precisely because it is on a different descriptive basis from quarterly growth; a small growth mean can coexist with substantial variation in the level.',
'A lagged dependent variable creates an explicitly dynamic description, but it does not guarantee that the residuals are serially independent. That is why the covariance choice accompanies, rather than substitutes for, the lag structure. The spread and bond-rate-change terms may also be correlated during a changing interest-rate environment. Their separate intervals describe partial associations conditional on that overlap. The recency emphasis addresses a different issue, namely which historical quarters receive most influence in the later fit, and should not be interpreted as an additional estimated coefficient in the monetary equation.'),
'P08': (
'The same production surprise may be attached to several disputes, so its empirical distribution need not have as many distinct values as the duration distribution. This is visible in the curvature summaries, which are deterministic transformations of those support points. The table should consequently be read as a description of dispute records rather than a count of independent macroeconomic shocks.',
'The favorable-surprise indicator creates a possible level discontinuity at zero without altering how duration is measured. Its coefficient is therefore a boundary contrast conditional on the smooth terms, not the average difference between every favorable and unfavorable dispute. The polynomial coefficients can be numerically large or small depending on the percentage-point construction, which is why their stated scales matter. Within the observed support the fitted curve is a descriptive summary; extending a cubic far beyond the recorded surprises could produce implausible duration predictions and is outside the question asked by these fits.'),
'P09': (
'The resource boundary uses a nearest observed quantile rather than an interpolated amount between households. Equality at that boundary is therefore a real household case. The full summaries refer to the complete positive observations before this small tail restriction, making it possible to see whether trimming the boundary changes the center or spread of the expenditure distribution appreciably.',
'A budget share is reported descriptively but is not the dependent variable in these equations. The log-spending relation and a share equation answer different questions, even though both can describe how food consumption changes across resources. The higher-order terms also share a common underlying input, so their individual standard errors can be substantial when the fitted curve remains informative over well-supported incomes. The central-support comparison deliberately reduces extrapolation pressure from the affluent tail. Its fit statistic applies to that restricted, analytically emphasized response distribution rather than to the original expenditure variance.'),
'P10': (
'Fertility levels are available for different lengths of time across identities. A long series does not imply a larger population, and a missing run does not establish zero births. The exposure measure therefore counts observed history only. This also makes the descriptive denominator clear: annual records contribute to the pooled distribution even when several records belong to the same country or area.',
'Previous fertility change is calculated before the support filter, so the first retained annual comparison can still use its actual preceding demographic movement. The level-time interaction then makes the interpretation of a fertility-level slope depend on historical position. A fitted convergence pattern may differ across decades even with a common set of reported coefficients. The clustered covariance recognizes repeated identities, while the absence of country intercept indicators leaves a pooled between-and-within association. That scope is appropriate for a compact demographic description, provided the coefficient is not presented as a purely within-country estimate.'),
'P11': (
'The temperature median and spread summarize absolute monthly conditions, while the lagged-anomaly distribution describes deviations from the seasonal reference. Those are different views of the same ocean record, not interchangeable temperature units. Calendar centering removes an average month pattern from the history measure but does not force every year to have the same seasonal amplitude or identical anomalies.',
'The prior-change coefficient can distinguish a recently rising anomaly from an equally large but falling anomaly. That distinction is absent from a model containing only a preceding level. At the same time, the seasonal pair has a smooth shape and may leave more complex month-specific behavior in the residuals. Serial-correlation adjustment allows some dependence in those residuals without adding further seasonal regressors. The reported comparison is consequently a compact description of persistence and timing, not a claim that the harmonic pair exhausts all periodic structure in the temperature observations.'),
'P12': (
'The annual difference uses weekly positions in the supplied dated series rather than searching for an exact calendar-date match in another year. Leap years therefore do not require synthetic observation dates. The harmonic phase separately uses the actual day of year. These choices preserve a clear distinction between an approximately annual comparison and the annual calendar pattern in the observed weeks.',
'The annual seasonal coefficients need not have the same sign because they locate different phases of a common cycle. A negative previous-change coefficient can also coexist with a positive mean increment if short-run reversals occur around a rising background. The intercept describes the fitted increment at the reference values of the other terms, rather than the concentration level at the beginning of the record. These distinctions are helpful when assessing the scale of the estimates: a small increment coefficient can matter cumulatively without being a direct estimate of the accumulated long-run concentration change.'),
'P13': (
'The zero-activity indicator is descriptive rather than a separate replacement rule for the logarithm. This matters because dropping quiet years would alter the cycle composition as well as the sample size. Annual changes in raw counts can be large near a peak even when changes on the compressed response scale look moderate; both summaries are retained to preserve that context.',
'The additional lags also consume observations at the start, so the common construction makes the baseline and expanded fits use the same retained history. Their fit comparison consequently reflects a richer conditioning set rather than a hidden difference in initial years. The later support still changes that history explicitly. An apparent improvement there can reflect a different mix of cycles and record quality, as well as recency emphasis. The coefficient table exposes those specification choices without treating the solar process as a set of independent annual draws or an externally validated forecasting model.'),
'P14': (
'Annual volume change can be negative while current inflow remains historically high. Reading its direction beside the median of the inflow level avoids confusing a decline with a low-flow state. The period descriptor similarly concerns a level regime, whereas the history variables concern continuity across adjacent years. These are complementary descriptions of the river record and remain distinct in construction.',
'The extended period coefficient is a conditional contrast after prior inflow and gradual drift are accounted for. Because past inflow itself reflects earlier regime conditions, that coefficient is not the total descriptive difference between the early and late sample means. The later fit instead asks about within-period persistence. Its time gradient can differ because it no longer spans the early level contrast. Such differences are informative about the chosen historical descriptions, but do not adjudicate a physical explanation of the break without additional hydrological evidence beyond this packaged series.'),
'P15': (
'The progression outcome is not converted into a binary diagnosis or a treatment-success label. Keeping its quantitative scale preserves information about severity differences within this cohort. The total-cholesterol summary also remains distinct from HDL cholesterol, since they describe different parts of the lipid profile. No missing category name or clinical unit is supplied by inference from the numerical magnitudes.',
'The larger metabolic conditioning set may change the body-mass coefficient because correlated baseline markers describe overlapping patient risk profiles. That is a feature of conditional prediction rather than evidence that an earlier association was a causal bias estimate. The sex-category contrast is also a recorded-code comparison and is not assigned a biological interpretation that the package does not document. The restricted age-support fit can reveal whether the continuous-marker pattern persists among more mature adults. Its uncertainty remains uncertainty about regression coefficients, rather than an individualized progression interval for a new patient.'),
'C01': (
'The growth construction consumes an initial observation, while the later calendar boundary removes a further early comparison for the stated postwar support. These losses are reported relative to the complete constructed history. The short record makes each retained year consequential: a single military expansion or contraction can noticeably change a descriptive distribution without representing a large fraction of calendar time.',
'The armed-forces and unemployment terms can move together or offset one another, so their coefficients are conditional on the output-growth comparison rather than simple accounting identities. Population growth likewise need not translate mechanically into employment growth at the annual horizon. The dynamic content here comes from real first differences and growth rates; no artificial lag is added merely to decorate a time-series label. This keeps the extended equation estimable in the small historical record while addressing the substantive concern that common aggregate level trends should not dominate the entire empirical result.'),
'C02': (
'The complete-frame centering point is fixed before the acid filter, so the interaction reference does not silently change when the retained sample is summarized. The lower-throughput support likewise does not redefine the raw operating measurement. These choices make operational comparisons interpretable even though the data are too small to map every combination of acid, temperature and throughput independently.',
'The centered interaction leaves both main terms in the equation. Its coefficient changes how the temperature association varies with intensity, rather than replacing either variable with a different engineering quantity. The restricted support can narrow the leverage of high-throughput runs while also reducing precision, and the residual-degrees-of-freedom row makes that tradeoff visible. Since no independent calibration variance is supplied, the inverse-throughput rule is stated as an analytic assumption. It can be compared with the unweighted fits without misrepresenting its relative influence as an instrument-certified measurement accuracy.'),
'C03': (
'The annual growth summary compares index levels over a year, whereas the annual-lag term preserves the earlier monthly increment. Their disagreement in a given month can reveal a short-run reversal within a longer expansion. This makes both worth reporting despite their shared calendar horizon. The original index scale remains available for describing the level coverage of the industrial record.',
'The annual lag is calculated before the calendar restriction, preserving the actual prior growth observation at the retained boundary. The time gradient then refers to a shift in mean monthly growth conditional on that history, rather than a trend in the turnover index level. Recency emphasis changes the influence of later industrial episodes, while the harmonic pair continues to describe smooth calendar timing. Those separate roles matter when reading a coefficient change across fits: a different conditional slope does not by itself reveal whether immediate momentum, seasonal composition or the selected economic window is responsible.')
}
for pid,(a,b) in DETAILS.items():
    DESIGNS[pid]['story1'] += '\n\n'+a
    DESIGNS[pid]['story2'] += '\n\n'+b

# Construction uses its own semantic vocabulary; printed regression labels belong
# only to the estimation section and its script.
PRINT_LABELS = {
'P01': ['Enterprise appraisal','Productive capacity','Secular progression','Earlier expenditure'],
'P02': ['Coinsurance burden','Morbidity load','Functional constraint','Deductible contract','Incentive payment','Adverse health','Contract ceiling'],
'P03': ['Disposable resources','Labor-market slack','Consumption inertia','Financing return','Price pressure','Capital expenditure'],
'P04': ['Maturity profile','Educational attainment','Resource rank','Party commitment','Settlement scale','Ideological separation'],
'P05': ['Fare expense','Journey duration','Access delay','Car-resource interaction','Air-group exposure'],
'P06': ['Financial resources','Morbidity count','Insurance status','Seniority profile','Educational history','Female category','Transfer composition'],
'P07': ['Income expansion','Opportunity spread','Monetary inertia','Yield movement','Price increment'],
'P08': ['Industrial surprise','Shock bending','Shock asymmetry','Expansion state','Dispute extent'],
'P09': ['Budget resources','Budget bending','Budget asymmetry','Budget tail shape','Food allocation'],
'P10': ['Prior birth intensity','Calendar progression','Demographic inertia','Later-era contrast','Transition interaction','Birth intensity'],
'P11': ['Prior ocean conditions','Secular drift','Thermal momentum','Seasonal wave','Seasonal phase','Ocean history'],
'P12': ['Recent concentration movement','Annual wave','Annual phase','Secular acceleration','Longer-horizon increment'],
'P13': ['Prior solar intensity','Intermediate solar history','Distant solar history','Secular movement','Extended solar history','Activity increment'],
'P14': ['Prior river flow','Secular gradient','Historical contrast','Earlier river history','Volume increment'],
'P15': ['Mass index','Pressure profile','Adult maturity','Triglyceride signal','HDL marker','Sex-code contrast','Serum total'],
'C01': ['Economic output expansion','Jobless movement','Military movement','Demographic expansion','Price-index movement'],
'C02': ['Plant throughput','Coolant condition','Chemical condition','Thermal coupling','Quadratic throughput'],
'C03': ['Recent turnover movement','Historical growth','Calendar wave','Calendar phase','Secular expansion','Accumulated turnover increment']
}
for pid, names in PRINT_LABELS.items():
    design = DESIGNS[pid]
    original = design['labels'].copy()
    assert len(names) == len(original)
    design['construction_labels'] = original
    design['labels'] = dict(zip(original, names))
    for field in ['story2','interpretation','scale_note','restriction_note','weight_note']:
        for key, old in sorted(original.items(), key=lambda pair:-len(pair[1])):
            design[field] = design[field].replace(old, design['labels'][key])

# Fractional cost sharing and logarithmic resources have natural economic increments.
import math
DESIGNS['P02']['scale'] = .1
DESIGNS['P02']['scale_note'] = 'Coinsurance burden is divided by {scale}, making its slope a ten-percentage-point coinsurance contrast'
for pid in ['P06','P09']:
    DESIGNS[pid]['scale'] = math.log(2)
    name = DESIGNS[pid]['labels']['x_main']
    DESIGNS[pid]['scale_note'] = name+' is divided by {scale}, the natural logarithm of two, so its linear component describes a doubling of resources'
    if pid == 'P09':
        DESIGNS[pid]['scale_note'] += '; the higher powers retain their constructed scales'
DESIGNS['P12']['story1'] = DESIGNS['P12']['story1'].replace('synthetic observation dates','invented observation dates')

DESIGNS['P04']['story1'] = DESIGNS['P04']['story1'].replace('educational attainment', 'education credentials')
DESIGNS['P04']['definitions'] = DESIGNS['P04']['definitions'].replace('ideological separation', 'ideological distance')

for design in DESIGNS.values():
    design['definitions'] = design['definitions'].replace('full-sample', 'available-source').replace('complete-frame {cap}', 'available-source {cap}').replace('complete-frame quantiles', 'available-source quantiles')

# Each routine assembles the matrix and inference appropriate to its empirical
# structure. Shared output formatting is deliberately separate from fitting.
A4_ROUTINES = {
'P01': '''def estimate_company_investment(company_rows, specification):
    appraisal = company_rows[PRIMARY_INPUT]
    equipment_terms = [term for term in specification["terms"] if term != "x_main"]
    company_design = company_rows[equipment_terms].astype(float).copy()
    company_design.insert(0, "x_main", appraisal / specification["scale"])
    if specification["indicators"]:
        company_names = sorted(frame["entity"].unique())
        for company in company_names[1:]:
            company_design["Firm: " + company] = company_rows["entity"].eq(company).astype(float)
    company_design = sm.add_constant(company_design, has_constant="add")
    exposure = company_rows["size"] if specification["restricted"] else np.ones(len(company_rows))
    investment_fit = sm.WLS(company_rows["y"], company_design, weights=exposure)
    inference = {}
    if specification["cov_type"] == "cluster":
        inference["groups"] = company_rows["entity"]
        inference["use_correction"] = True
    result = investment_fit.fit(cov_type=specification["cov_type"], cov_kwds=inference, use_t=True)
    return result, company_design, exposure
''',
'P02': '''def estimate_outpatient_demand(visit_rows, contract):
    ordered_health = contract["terms"]
    visit_design = visit_rows.reindex(columns=ordered_health).astype(float)
    visit_design.loc[:, "x_main"] = visit_rows[PRIMARY_INPUT] / contract["scale"]
    visit_design = sm.add_constant(visit_design, has_constant="add")
    if contract["restricted"]:
        precision = np.reciprocal(1 + 10 * visit_rows["z"].to_numpy())
        visit_estimator = sm.WLS(visit_rows["y"], visit_design, weights=precision)
    else:
        precision = np.ones(visit_rows.shape[0])
        visit_estimator = sm.OLS(visit_rows["y"], visit_design)
    result = visit_estimator.fit(cov_type=contract["cov_type"], use_t=True)
    return result, visit_design, precision
''',
'P03': '''def estimate_consumption_adjustment(quarter_rows, equation):
    growth_inputs = {term: quarter_rows[term].to_numpy() for term in equation["terms"]}
    growth_inputs["x_main"] = quarter_rows[PRIMARY_INPUT].to_numpy() / equation["scale"]
    growth_design = pd.DataFrame(growth_inputs, index=quarter_rows.index)
    growth_design = sm.add_constant(growth_design, has_constant="add")
    population_exposure = quarter_rows["size"] if equation["restricted"] else np.ones(len(quarter_rows))
    if equation["restricted"]:
        growth_regression = sm.WLS(quarter_rows["y"], growth_design, weights=population_exposure)
    else:
        growth_regression = sm.OLS(quarter_rows["y"], growth_design)
    dependence = {"maxlags": equation["maxlags"]} if equation["cov_type"] == "HAC" else {}
    result = growth_regression.fit(cov_type=equation["cov_type"], cov_kwds=dependence, use_t=True)
    return result, growth_design, population_exposure
''',
'P04': '''def estimate_news_frequency(respondents, comparison):
    survey_design = pd.DataFrame(index=respondents.index)
    for characteristic in comparison["terms"]:
        survey_design[characteristic] = respondents[PRIMARY_INPUT] if characteristic == "x_main" else respondents[characteristic]
    survey_design["x_main"] /= comparison["scale"]
    survey_design.insert(0, "const", np.ones(len(respondents)))
    inverse_maturity = np.ones(len(respondents))
    if comparison["restricted"]:
        inverse_maturity = np.reciprocal(respondents[PRIMARY_INPUT].to_numpy(dtype=float))
        survey_model = sm.WLS(respondents["y"], survey_design, weights=inverse_maturity)
    else:
        survey_model = sm.OLS(respondents["y"], survey_design)
    result = survey_model.fit(cov_type=comparison["cov_type"], use_t=True)
    return result, survey_design, inverse_maturity
''',
'P05': '''def estimate_travel_selection(alternatives, choice_equation):
    travel_design = alternatives.loc[:, choice_equation["terms"]].astype(float).copy()
    travel_design["x_main"] = alternatives[PRIMARY_INPUT] / choice_equation["scale"]
    if choice_equation["indicators"]:
        mode_levels = sorted(frame["mode_key"].unique())
        mode_block = {"Transport category: " + str(category): alternatives["mode_key"].eq(category).astype(float) for category in mode_levels[1:]}
        travel_design = pd.concat([travel_design, pd.DataFrame(mode_block)], axis=1)
    travel_design.insert(0, "const", 1.0)
    party_exposure = alternatives["size"] if choice_equation["restricted"] else np.ones(len(alternatives))
    choice_model = sm.WLS(alternatives["y"], travel_design, weights=party_exposure)
    traveler_covariance = {}
    if choice_equation["cov_type"] == "cluster":
        traveler_covariance = dict(groups=alternatives["entity"], use_correction=True)
    result = choice_model.fit(cov_type=choice_equation["cov_type"], cov_kwds=traveler_covariance, use_t=True)
    return result, travel_design, party_exposure
''',
'P06': '''def estimate_prescription_profile(participants, spending_equation):
    resource_vector = participants[PRIMARY_INPUT] / spending_equation["scale"]
    spending_columns = []
    for key in spending_equation["terms"]:
        spending_columns.append(resource_vector if key == "x_main" else participants[key])
    spending_design = pd.concat(spending_columns, axis=1)
    spending_design.columns = spending_equation["terms"]
    spending_design = sm.add_constant(spending_design, has_constant="add")
    morbidity_precision = np.ones(len(participants))
    if spending_equation["restricted"]:
        morbidity_precision = 1 / (1 + participants["z"])
    spending_model = sm.WLS(participants["y"], spending_design, weights=morbidity_precision)
    result = spending_model.fit(cov_type=spending_equation["cov_type"], use_t=True)
    return result, spending_design, morbidity_precision
''',
'P07': '''def estimate_monetary_adjustment(monetary_record, dynamics):
    monetary_design = monetary_record[dynamics["terms"]].copy()
    monetary_design["x_main"] = monetary_record[PRIMARY_INPUT].div(dynamics["scale"])
    monetary_design = sm.add_constant(monetary_design, has_constant="add")
    recent_emphasis = np.ones(monetary_record.shape[0])
    if dynamics["restricted"]:
        distance = monetary_record["tick"] - monetary_record["tick"].max()
        recent_emphasis = np.exp2(distance / 20)
    money_equation = sm.WLS(monetary_record["y"], monetary_design, weights=recent_emphasis)
    money_covariance = {}
    if dynamics["cov_type"] == "HAC":
        money_covariance["maxlags"] = dynamics["maxlags"]
    result = money_equation.fit(cov_type=dynamics["cov_type"], cov_kwds=money_covariance, use_t=True)
    return result, monetary_design, recent_emphasis
''',
'P08': '''def estimate_dispute_curve(disputes, curvature):
    polynomial = {key: disputes[key] for key in curvature["terms"]}
    polynomial["x_main"] = disputes[PRIMARY_INPUT] / curvature["scale"]
    dispute_design = pd.DataFrame(polynomial)
    dispute_design.insert(0, "const", 1.0)
    surprise_precision = np.ones(disputes.shape[0])
    if curvature["restricted"]:
        squared_surprise = np.square(disputes[PRIMARY_INPUT])
        surprise_precision = np.divide(1, 1 + squared_surprise)
        duration_equation = sm.WLS(disputes["y"], dispute_design, weights=surprise_precision)
    else:
        duration_equation = sm.OLS(disputes["y"], dispute_design)
    result = duration_equation.fit(cov_type=curvature["cov_type"], use_t=True)
    return result, dispute_design, surprise_precision
''',
'P09': '''def estimate_food_budget(households, budget_curve):
    budget_terms = budget_curve["terms"]
    budget_array = np.column_stack([households[PRIMARY_INPUT] if key == "x_main" else households[key] for key in budget_terms])
    primary_position = budget_terms.index("x_main")
    budget_array[:, primary_position] /= budget_curve["scale"]
    budget_design = pd.DataFrame(budget_array, columns=budget_terms, index=households.index)
    budget_design = sm.add_constant(budget_design, has_constant="add")
    resource_precision = np.ones(len(households))
    if budget_curve["restricted"]:
        resource_precision = np.reciprocal(households["size"].to_numpy())
    food_model = sm.WLS(households["y"], budget_design, weights=resource_precision)
    result = food_model.fit(cov_type=budget_curve["cov_type"], use_t=True)
    return result, budget_design, resource_precision
''',
'P10': '''def estimate_demographic_transition(country_history, transition):
    transition_design = country_history[transition["terms"]].astype(float).copy()
    transition_design["x_main"] = country_history[PRIMARY_INPUT]
    calendar_reference = frame["clock"].min()
    transition_design["clock"] = (country_history["clock"] - calendar_reference) / transition["scale"]
    transition_design = sm.add_constant(transition_design, has_constant="add")
    country_exposure = np.ones(len(country_history))
    if transition["restricted"]:
        country_exposure = 1 / country_history["size"]
    transition_model = sm.WLS(country_history["y"], transition_design, weights=country_exposure)
    country_inference = {}
    if transition["cov_type"] == "cluster":
        country_inference.update(groups=country_history["entity"], use_correction=True)
    result = transition_model.fit(cov_type=transition["cov_type"], cov_kwds=country_inference, use_t=True)
    return result, transition_design, country_exposure
''',
'P11': '''def estimate_ocean_conditions(monthly_ocean, seasonal_equation):
    ocean_basis = monthly_ocean[seasonal_equation["terms"]].copy()
    ocean_basis["x_main"] = monthly_ocean[PRIMARY_INPUT]
    ocean_basis["z"] = monthly_ocean["z"] / seasonal_equation["scale"]
    ocean_basis = sm.add_constant(ocean_basis, has_constant="add")
    ocean_precision = np.ones(len(monthly_ocean))
    if seasonal_equation["restricted"]:
        elapsed_from_end = monthly_ocean["tick"].to_numpy() - monthly_ocean["tick"].max()
        ocean_precision = np.power(2.0, elapsed_from_end / 120)
    ocean_fit = sm.WLS(monthly_ocean["y"], ocean_basis, weights=ocean_precision)
    seasonal_dependence = {}
    if seasonal_equation["cov_type"] == "HAC":
        seasonal_dependence = {"maxlags": seasonal_equation["maxlags"]}
    result = ocean_fit.fit(cov_type=seasonal_equation["cov_type"], cov_kwds=seasonal_dependence, use_t=True)
    return result, ocean_basis, ocean_precision
''',
'P12': '''def estimate_atmospheric_increment(weekly_record, increment_equation):
    increment_columns = []
    for component in increment_equation["terms"]:
        values = weekly_record[PRIMARY_INPUT] if component == "x_main" else weekly_record[component]
        if component == "u":
            values = values / increment_equation["scale"]
        increment_columns.append(values.to_numpy())
    increment_design = pd.DataFrame(np.column_stack(increment_columns), columns=increment_equation["terms"], index=weekly_record.index)
    increment_design.insert(0, "const", 1.0)
    atmospheric_emphasis = np.ones(len(weekly_record))
    if increment_equation["restricted"]:
        atmospheric_emphasis = np.exp2((weekly_record["tick"] - weekly_record["tick"].max()) / 520)
    increment_model = sm.WLS(weekly_record["y"], increment_design, weights=atmospheric_emphasis)
    bandwidth = {"maxlags": increment_equation["maxlags"]} if increment_equation["cov_type"] == "HAC" else {}
    result = increment_model.fit(cov_type=increment_equation["cov_type"], cov_kwds=bandwidth, use_t=True)
    return result, increment_design, atmospheric_emphasis
''',
'P13': '''def estimate_solar_history(annual_activity, history_equation):
    solar_history = annual_activity.loc[:, history_equation["terms"]].copy()
    solar_history.loc[:, "x_main"] = annual_activity[PRIMARY_INPUT]
    if "u" in history_equation["terms"]:
        solar_history["u"] = solar_history["u"].div(history_equation["scale"])
    solar_history.insert(0, "const", np.ones(annual_activity.shape[0]))
    observation_emphasis = np.ones(len(annual_activity))
    if history_equation["restricted"]:
        distance_to_end = annual_activity["tick"].max() - annual_activity["tick"]
        observation_emphasis = np.exp2(-distance_to_end / 100)
    solar_equation = sm.WLS(annual_activity["y"], solar_history, weights=observation_emphasis)
    serial_adjustment = dict(maxlags=history_equation["maxlags"]) if history_equation["cov_type"] == "HAC" else {}
    result = solar_equation.fit(cov_type=history_equation["cov_type"], cov_kwds=serial_adjustment, use_t=True)
    return result, solar_history, observation_emphasis
''',
'P14': '''def estimate_river_persistence(annual_inflow, flow_equation):
    flow_columns = {term: annual_inflow[term].to_numpy() for term in flow_equation["terms"]}
    flow_columns["x_main"] = annual_inflow[PRIMARY_INPUT].to_numpy()
    if "z" in flow_columns:
        flow_columns["z"] = flow_columns["z"] / flow_equation["scale"]
    flow_design = pd.DataFrame(flow_columns, index=annual_inflow.index)
    flow_design = sm.add_constant(flow_design, has_constant="add")
    hydrological_emphasis = np.ones(annual_inflow.shape[0])
    if flow_equation["restricted"]:
        hydrological_emphasis = 2.0 ** ((annual_inflow["tick"] - annual_inflow["tick"].max()) / 30)
    river_model = sm.WLS(annual_inflow["y"], flow_design, weights=hydrological_emphasis)
    persistence_covariance = {}
    if flow_equation["cov_type"] == "HAC":
        persistence_covariance["maxlags"] = flow_equation["maxlags"]
    result = river_model.fit(cov_type=flow_equation["cov_type"], cov_kwds=persistence_covariance, use_t=True)
    return result, flow_design, hydrological_emphasis
''',
'P15': '''def estimate_progression_profile(patients, clinical_profile):
    progression_design = patients[clinical_profile["terms"]].copy()
    progression_design["x_main"] = patients[PRIMARY_INPUT]
    progression_design["z"] /= clinical_profile["scale"]
    progression_design = sm.add_constant(progression_design, has_constant="add")
    mass_precision = np.ones(len(patients))
    if clinical_profile["restricted"]:
        mass_precision = 1 / patients[PRIMARY_INPUT].pow(2)
        progression_model = sm.WLS(patients["y"], progression_design, weights=mass_precision)
    else:
        progression_model = sm.OLS(patients["y"], progression_design)
    result = progression_model.fit(cov_type=clinical_profile["cov_type"], use_t=True)
    return result, progression_design, mass_precision
''',
'C01': '''def estimate_postwar_employment(annual_economy, growth_comparison):
    employment_basis = annual_economy[growth_comparison["terms"]].astype(float)
    employment_basis["x_main"] = annual_economy[PRIMARY_INPUT] / growth_comparison["scale"]
    employment_basis.insert(0, "const", 1.0)
    population_influence = np.ones(annual_economy.shape[0])
    if growth_comparison["restricted"]:
        population_influence = annual_economy["size"].to_numpy()
    employment_equation = sm.WLS(annual_economy["y"], employment_basis, weights=population_influence)
    annual_dependence = {}
    if growth_comparison["cov_type"] == "HAC":
        annual_dependence.update(maxlags=growth_comparison["maxlags"])
    result = employment_equation.fit(cov_type=growth_comparison["cov_type"], cov_kwds=annual_dependence, use_t=True)
    return result, employment_basis, population_influence
''',
'C02': '''def estimate_absorption_loss(operating_runs, operating_equation):
    operating_basis = operating_runs.reindex(columns=operating_equation["terms"]).copy()
    operating_basis["x_main"] = operating_runs[PRIMARY_INPUT] / operating_equation["scale"]
    operating_basis = sm.add_constant(operating_basis, has_constant="add")
    throughput_precision = np.ones(len(operating_runs))
    if operating_equation["restricted"]:
        throughput_precision = np.reciprocal(np.square(operating_runs[PRIMARY_INPUT].to_numpy(dtype=float)))
    absorption_equation = sm.WLS(operating_runs["y"], operating_basis, weights=throughput_precision)
    result = absorption_equation.fit(cov_type=operating_equation["cov_type"], use_t=True)
    return result, operating_basis, throughput_precision
''',
'C03': '''def estimate_industrial_momentum(monthly_industry, turnover_equation):
    industry_terms = turnover_equation["terms"]
    industry_design = pd.DataFrame(index=monthly_industry.index)
    for term in industry_terms:
        industry_design[term] = monthly_industry[PRIMARY_INPUT] if term == "x_main" else monthly_industry[term]
        if term == "v":
            industry_design[term] /= turnover_equation["scale"]
    industry_design = sm.add_constant(industry_design, has_constant="add")
    recent_industry = np.ones(len(monthly_industry))
    if turnover_equation["restricted"]:
        months_from_end = monthly_industry["tick"] - monthly_industry["tick"].max()
        recent_industry = np.exp2(months_from_end / 60)
    turnover_model = sm.WLS(monthly_industry["y"], industry_design, weights=recent_industry)
    turnover_dependence = {"maxlags": turnover_equation["maxlags"]} if turnover_equation["cov_type"] == "HAC" else {}
    result = turnover_model.fit(cov_type=turnover_equation["cov_type"], cov_kwds=turnover_dependence, use_t=True)
    return result, industry_design, recent_industry
'''
}
DESIGNS['P04']['story1'] = DESIGNS['P04']['story1'].replace('ideological separation','ideological distance')

DESIGNS['P11']['definitions'] = DESIGNS['P11']['definitions'].replace('complete-frame mean for that calendar month', 'available-source mean for that calendar month')
DESIGNS['C03']['definitions'] = DESIGNS['C03']['definitions'].replace('complete-frame average growth', 'available-source average growth')

DESIGNS['P11']['interpretation'] = DESIGNS['P11']['interpretation'].replace('Prior ocean conditions measures', 'The Prior ocean conditions term measures')
DESIGNS['P03']['scale_note'] = 'Scaling Disposable resources by the divisor {scale} makes the displayed slope refer to a ten-unit income-growth contrast'
for pid, design in DESIGNS.items():
    label = design['labels'].get({'P10':'clock','P11':'z','P12':'u','P13':'u','P14':'z','P15':'z','C03':'v'}.get(pid,'x_main'))
    if label and design['scale_note'].startswith(label+' is divided'):
        design['scale_note'] = 'The '+label+' regressor'+design['scale_note'][len(label):]
