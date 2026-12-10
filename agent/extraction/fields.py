"""Field rules driven by typed evidence rather than by keywords matched against a whole thread.

Every decision reads the customer's own current clauses, respects polarity and tense, and names
the clause it rests on. Weak signals must be corroborated before they can change an outcome.
"""

import re
from dataclasses import dataclass, replace
from datetime import date as Date

from agent.contracts import Escalation, SalesLead
from agent.extraction.conversation import (
    ALTERNATIVE_RE,
    CANCEL_MARKER_RE,
    CONDITIONAL_RE,
    CREATE_BOOKING_RE,
    EXISTING_BOOKING_RE,
    EXISTING_BOOKING_REFERENCE_RE,
    EXPLICIT_BOOKING_RE,
    NO_RESERVATION_RE,
    REQUEST_MARKER_RE,
    SELF_COLLECTION_RE,
    ConsentState,
    SlotState,
)
from agent.extraction.dates import (
    THIS_WEEK_RE,
    bare_numbers_allowed,
    date_hits,
    thread_today,
)
from agent.extraction.escalation import (
    CONSUMER_VENUE_RE,
    RESTRAINT_RE,
    consumer_filing,
    consumer_withdrawal,
    restraint_fault,
    restraint_retracted,
)
from agent.extraction.evidence import (
    Authority,
    Clause,
    Conversation,
    Evidence,
    Polarity,
    Strength,
    Temporal,
)
from agent.extraction.identity import vehicle_mentions

BOOKING_INTENTS = ("service_booking", "reschedule", "pickup_drop")
DEALERSHIP_DOMAIN: re.Pattern[str] | None = None  # built once the field patterns exist

# ---------------------------------------------------------------- escalation and mood
LEGAL_ACTION_RE = re.compile(
    r"legal (?:notice|action|route|steps)"
    r"|कानूनी (?:नोटिस|कार्रवाई)"
    r"|\bfir\b|एफआईआर|police (?:complaint|station|mein)|पुलिस (?:में|शिकायत)|\bthana\b|थाना"
    r"|file (?:a )?(?:case|suit)|case (?:file|dayar|karunga|karungi)|मुकदमा"
    r"|court (?:mein|jaunga|jaungi)"
    r"|अदालत (?:में|जाऊं)|sue (?:you|them)|notice (?:bhej|serve)"
    r"|vakil (?:se|ke through|ko)|वकील (?:से|के जरिए|को)|lawyer (?:se|ke through|ko|will|notice)"
    r"|through (?:my|our) lawyer|legal cell"
)
LEGAL_WITHDRAWAL_RE = re.compile(
    r"\b(?:withdraw|retract|drop)\b.{0,24}\b(?:legal (?:threat|action|notice)|police complaint|lawsuit)\b"
    r"|\blegal\b.{0,24}\b(?:wap[ai]s|withdraw)\b|कानूनी.{0,26}वापस"
)
SAFETY_RE = re.compile(
    r"brake\w*\b[^.!?\n]{0,18}\b(?:fail\w*|not work\w*|nahi lag\w*|spongy|soft|gayab|jam\w*)\b"
    r"|\bbrake fail\w*|\bno brakes?\b"
    r"|ब्रेक\s?(?:फेल|नहीं लग|काम नहीं)|\bspongy\b|\bfire\b|\bsmok(?:e|es|ing|y)\b(?!\s?-?\s?free)"
    r"|धुआं|धुआँ|धुंआ|\bdhu[wv]?aa?n\b|\bdon'?t feel safe\b|\bfeel unsafe\b"
    r"|आग लग|\bcaught fire\b|\bburning smell\b|jalne ki (?:smell|bu)|जलने की"
    r"|\bunsafe\b|\bnot safe\b|\bdangerous\b|\bkhatarnak\b|खतरनाक|सुरक्षित नहीं|\bjaan ka khatra\b"
    r"|\baccident\b|\balmost hit\b|टक्कर|\bstuck (?:on|in) (?:the )?(?:road|highway)\b"
    r"|बीच (?:रोड|सडक|रास्ते)|\bbreakdown\b|\btow\b|\btowing\b|\btow karwa"
    r"|steering\s?(?:fail|jam|lock|heavy ho|chhod)|स्टीयरिंग\s?(?:जाम|भारी|फेल)"
    r"|\bairbag\b.{0,20}(?:open|khul|deploy)|wheel (?:came off|nikal gaya)"
    r"|(?:\b(?:brake )?pedal\b|पैडल).{0,36}(?:\bs[iau]nk\w*\b|\bbottom\w* out\b"
    r"|\b(?:go\w*|drop\w*|travel\w*|push\w*)\b.{0,18}\b(?:floor|bottom)\b"
    r"|neeche (?:tak|chal\w*|ja\w*)|नीचे (?:तक|चल|जा))"
    r"|\bsteering\b.{0,22}\b(?:became unresponsive|stopped responding)\b"
    r"|\b(?:tyre|tire)\s+sidewall\s+(?:has|is|was)\b.{0,16}\b(?:cut|gouge|bulge|split|tear|damag)\w*"
    r"|\b(?:tyre|tire)\s+(?:has|with)\b.{0,16}\bsidewall\s+(?:cut|gouge|bulge|split|tear|damag)\w*"
)
STEERING_SYMPTOM_RE = re.compile(r"\bsteering\b.{0,24}\b(?:jhatka|jerk\w*|pull\w*|tug\w*)\b")
LOSS_OF_CONTROL_RE = re.compile(
    r"\blost control\b"
    r"|\b(?:pulled|veered|swerved)\s+(?:sharply|hard|suddenly)\b"
    r"|\bapne aap\b.{0,28}\b(?:kheench|mud)\w*\b"
)
RESOLVED_RE = re.compile(
    r"\bno (?:more|longer) (?:smoke|smell|problem)|theek ho gaya|ठीक हो गया|\bfixed\b|\bsorted\b"
    r"|\bresolved\b|\bab (?:theek|sahi|fine|ok) hai\b|अब (?:ठीक|सही) है|\bworking fine\b"
    r"|\bworking (?:properly|normally) now\b"
    r"|\bno issue now\b|\bthik ho gaya\b|\bsolve ho gaya\b|\bbaad mein theek\b|\bab (?:bilkul )?sahi hai\b"
    r"|\b(?:now (?:work|works|are working)|(?:work|works|are working) now) (?:fine|normally|properly)\b"
)
VEHICLE_SAFE_NOW_RE = re.compile(
    r"\b(?:car|vehicle)\b.{0,8}\b(?:fine now|safe to drive now|back to normal)\b"
)
ABUSE_RE = re.compile(
    r"\bchor\b|चोर|\bthug\b|\bcheat\w*\b|धोखा|धोखेबाज|\bfraud\b|\bscammer\w*\b|\bghatiya\b|घटिया"
    r"|\bbekaar\b(?!\s+(?:chakkar|trip)\b)|बेकार(?!\s+चक्कर)|\bfaltu\b|\bfaaltu\b"
    r"|\bworst\b|\brubbish\b|\bnonsense\b|\bpathetic\b"
    r"|\bbadtameez\b|बदतमीज|\bshameless\b|\bbesharam\b|\bidiot\b|\bstupid\b|\buseless\b|\bdisgusting\b"
    r"|\bluteray?\b|लूट|\bloot (?:rahe|liya)\b|\bblackmail\b"
)
DIRECT_ABUSE_RE = re.compile(
    r"\b(?:nikamm[eai]|nalayak|naalayak|bedimaa[kg])\b|निकम्म|नालायक"
    r"|\b(?:aap|tum)\s+(?:log\s+)?(?:jhoot[he]*|jhooth[ea]*)\s+h[oae]\b"
    r"|\bbewakoof bana\w*\b.{0,18}\b(?:ho|aap|tum)\b"
    r"|\b(?:your (?:shop|dealership|workshop|service)|you are running)\b.{0,14}\b(?:a )?scam\b"
)
DIRECT_NEGATED_ABUSE_RE = re.compile(r"\b(?:aap|tum)\s+(?:log\s+)?kaam ke (?:layak|laayak) nahi\s+h[oae]\b")
DIRECT_BLAME_RE = re.compile(
    r"\bgalti (?:tumhari|aapki)\b|\byour fault\b|\bhow dare you\b"
    r"|\b(?:time|samay)\b.{0,25}\bvalue\b.{0,15}\b(?:aapko|tumhe)\b"
)
_ABOUT_US = (
    r"\babout (?:you\b|this (?:place|dealership|workshop|service)\b"
    r"|your\b(?:\s+\w+){0,4}?\s+(?:dealership|workshop|staff|people|team|service|garage|showroom)\b)"
)
_PUBLIC_VENUE = (
    r"\b(?:online|google|facebook|insta\w*|twitter|youtube|social media|reviews?|everywhere|publicly|everyone"
    r"|every|all)\b"
)
PUBLIC_THREAT_RE = re.compile(
    r"(?:review|rating)\w*\s?(?:likh|daal|dalung|dunga|dungi|post|kar dunga|de dunga)"
    r"|(?:google|facebook|twitter|insta\w*|youtube|social media|फेसबुक|गूगल|ट्विटर)"
    r"[^.!?\n]{0,60}(?:review|post|reel|video|bata|likh|daal|expose|tag)"
    r"|(?:review|post|reel|video)[^.!?\n]{0,60}(?:google|facebook|twitter|insta\w*|youtube|social media)"
    r"|\b(?:post|leave|write|share) (?:a |an )?(?:negative|bad|one.star) (?:review|rating)\b"
    r"|(?:post|upload|make|put up)\s(?:a |an )?(?:reel|video|post|story|screenshot)\b"
    r"[^.!?\n]{0,80}\b(?:tag|warn|expose|everyone|public|dekh lena)\b"
    r"|\bsabko bata\w*\b|सबको बता|\bexpose\b|\bwarn everyone\b|\blet everyone (?:see|know)\b"
    r"|\bhow you treat\b|\bmedia\b.{0,20}(?:jaunga|jaungi|bata)"
    # A first-person promise to publish about us somewhere public: "I'll write about you on every
    # review site". "I'll tell my wife about your exchange offer" is not one.
    r"|\b(?:i|we)(?:'ll|’ll| will| shall| am going to| would)\s+(?:\w+\s+){0,2}?"
    r"(?:post|write|leave|share|put|upload|publish|tell|tweet)\b[^.!?\n]{0,50}"
    rf"(?:{_ABOUT_US}[^.!?\n]{{0,40}}{_PUBLIC_VENUE}|{_PUBLIC_VENUE}[^.!?\n]{{0,40}}{_ABOUT_US}"
    r"|\b(?:every|all|each|any)\s+(?:\w+\s+){0,2}?(?:reviews?|ratings?|sites?|platforms?|forums?)\b)"
    r"|\b(?:give|leave|rate)\s+(?:you|u|it|this|your \w+)?\s*(?:a |an )?(?:one|1|zero|0|half)[- ]?stars?\b"
    r"|\btweet\w*\s+about\b|\btag (?:you|your)\b"
    r"|(?:रिव्यू|रेटिंग)[^।.!?\n]{0,30}(?:लिख|डाल|पोस्ट)"
)
# A promised review that praises us is not a threat, unless the praise is negated ("not good").
PAST_PRAISE_RE = re.compile(r"\bused to\b|\bwas\b|\bwere\b|\bpehle\b|\bearlier\b")
PRAISE_RE = re.compile(
    r"\b(?:good(?! for nothing| (?:morning|evening|afternoon|night|day)\b)|great|positive|excellent|nice"
    r"|best|glowing|badhiya|achh?a|acch?a"
    r"|5[- ]?star|five[- ]?star)\b|बढ़िया|बढिया|अच्छ"
)
LOW_RATING_RE = re.compile(r"\b(?:one|1|zero|0|half|no)[- ]?stars?\b")
# A concrete grievance in the same message: profanity aimed at it is anger.
# A grievance about the dealership's work, not the customer's own situation ("I'm still not ready").
GRIEVANCE_RE = re.compile(
    r"\b(?:car|vehicle|gaadi|it|bill|invoice|work|repair)\b[^.!?]{0,25}"
    r"\b(?:still not|not (?:yet )?(?:ready|fixed|done|working)|(?:ready|theek|thik) nahi)\b"
    r"|\bcharged? (?:me )?(?:twice|double)\b|\bovercharg\w*|\bdouble charg\w*"
    r"|\bwrong (?:bill|invoice|amount|charge)\b|\bridiculous\b|\bunacceptable\b"
    r"|\b(?:nobody|no one)\b[^.!?]{0,25}\b(?:called|replied|answered|responded|picked|helped|came)\b"
)
# Profanity about traffic, or as an intensifier of praise ("fucking fast"), is not aimed at us.
PROFANITY_ELSEWHERE_RE = re.compile(
    r"\b(?:bloody|damn|fucking|f\w*ing|crap|shitty|wtf)\b[^.!?]{0,12}?\b(?:traffic|rain|weather|jam|roads?|fast"
    r"|quick|cheap|good|great|awesome|amazing)\b"
)
# Profanity is rage when it is aimed at a grievance ("bloody ridiculous"), not at traffic.
PROFANITY_RE = re.compile(r"\bbloody\b|\bdamn(?:ed)?\b|\bcrap\b|\bsh[i1]t+\w*\b|\bbakwas\b|बकवास")
# Strong profanity is anger unless it is aimed elsewhere or intensifies praise.
STRONG_PROFANITY_RE = re.compile(r"\bf+u+c*k\w*\b|\bbullshit\b|\bwtf\b")
# A threat is about what the customer is going to do, not what they already did.
THREAT_INTENT_RE = re.compile(
    r"\b(?:will|gonna|going to|shall)\b|\b(?:i|we)['’]ll\b|\b\w+(?:unga|ungi|enge|ungaa)\b|\bdalung\w*\b"
    r"|\blikhung\w*\b|\bkar dung\w*\b|\bde dung\w*\b|\bbata dung\w*\b|\bagar\b|अगर"
    r"|(?:ूंगा|ूँगा|ूंगी|ूँगी|ेंगे|दूंगा|दूँगा|दूंगी)"
    r"|\bif\b|\botherwise\b|\bwarna\b|वरना|\btak nahi\b|\bdekh lena\b|देख लेना|\bthreat\w*\b"
)
REFUSAL_RE = re.compile(
    r"ek (?:rupaya|rupee|paisa) nahi|एक (?:रुपया|पैसा) नहीं|\bnahi (?:dunga|dungi)\b|नहीं (?:दूंगा|दूँगा|दूंगी)"
    r"|\bwill not pay\b|\bnot paying\b|\brefuse to pay\b|\bpaise wapas\b|पैसे वापस|\brefund karo\b"
)
FRUSTRATED_RE = re.compile(
    r"\bdisappoint\w*\b|\bfrustrat\w*\b|\bthak ga\w*\b|थक ग|\bpareshan\b|परेशान|\bannoyed\b|\bupset\b"
    r"|\bfed up\b|\bnot happy\b|\bunhappy\b|\bkhush nahi\b|खुश नहीं|\bhar baar\b|हर बार|\bevery time\b"
    r"|\bnobody (?:told|called|informed)\b|\bkoi (?:phone|call)"
    r"|कोई (?:फोन|फोन|कॉल)|\bwaiting since\b|\bwait kar\w*\b|\bintezaar\b|इंतजार|\bstill not\b"
    r"|\babhi bhi nahi\b"
    r"|हफ्ते हो गए|\bhafta ho gaya\b|\bhafte ho ga\w*\b|\bdin ho ga\w*\b|दिन हो गए"
    r"|\bdhyan (?:do|dijiye|rakhiye)\b"
    r"|ध्यान (?:दीजिए|दें)|🙄|😕|😤|😠|\bseriously\b|\bridiculous\b|\bunacceptable\b|\bpoor service\b"
)
POSITIVE_RE = re.compile(
    r"\bthank(?:s| you|s a lot| u)\b|\bshukriya\b|शुक्रिया|\bdhanyavad\b"
    r"|धन्यवाद|\bbahut (?:badhiya|achha|acha|accha)\b"
    r"|बहुत (?:बढिया|अच्छा)|\bsuperb\b|\bexcellent\b|\bvery (?:good|happy|nice)\b"
    r"|\bgreat (?:service|work|job|review|team|experience|support)\b"
    r"|\bkhush hu\w*\b|खुश हूँ|\bhappy with\b|\bsatisfied\b|\bappreciate\b|\bwell done\b"
    r"|\bbadhiya (?:hua|hui|tha)\b"
)
SHOUT_MIN_LETTERS = 10
SHOUT_MIN_RATIO = 0.9

# ---------------------------------------------------------------- intent
SERVICE_WORD_RE = re.compile(
    r"\bservic\w*\b|सर्विस|सर्विसिंग|\bslot\b|स्लॉट|\bappointment\b|\binspection\b|\bcheck ?up\b"
    r"|\bchecking\b|\bdekhna hai\b|देखना है|\bdikhana hai\b|दिखाना है|\boil change\b|\bwheel align\w*\b"
    r"|\bgaadi (?:la|le|dena|deni)\w*\b|\brepair\w*\b|मरम्मत|\bthik kar\w*\b"
    r"|\btheek kar\w*\b|ठीक कर|\bbanwa\w*\b|\bsahi kar\w*\b|\bjob card\b"
)
RESCHEDULE_VERB_RE = re.compile(
    r"\bresched\w*\b|\bshift\b|\bpostpone\b|\bprepone\b|\bpre-?pone\b|\bmove\b|\bbadal\s?(?:do|de|dijiye|den)\b"
    r"|बदल\s?(?:दो|दीजिए|दें)|\baage kar\w*\b|आगे कर|\bpeeche kar\w*\b|\btaal\s?(?:do|de)\b|टाल"
    r"|\bchange (?:the )?(?:slot|date|time|appointment|booking)\b|\btime change\b|\bdate change\b"
)
PICKUP_RE = re.compile(
    r"\bpick ?up\b|\bpick ?ed up\b|\bpick (?:my|the|it)\b|\bdoorstep\b|\bghar se (?:pick|le|utha)\w*\b"
    r"|घर से (?:पिक|ले|उठा)|\bcollect (?:my|the) car\b|\blene aa\w*\b|लेने आ|\butha\s?(?:lijiye|dijiye|lo|le)\b"
    r"|उठवा\s?(?:लीजिए|दीजिए|दो)|\bhome pick\b|\bdrop (?:back|home|at home)\b|\bdeliver (?:home|back)\b"
    r"|\bgaadi bhej (?:do|dijiye|den)\b|\bdriver bhej\w*\b|\bdriver send\b|\bsend (?:a |your )?driver\b"
    r"|\bghar (?:pe|par) drop\b"
    # Hinglish "ghar se le/utha" and Devanagari "घर से उठा" already read the source location as
    # what makes a request a pickup. English only read the literal word "car", so the same
    # request classified differently in English than in the other two scripts. Same concept.
    r"|\b(?:collect|pick ?up|pick|fetch)\b[^.!?]{0,40}\bfrom (?:my |our |the |his |her )?"
    r"(?:home|house|place|residence|address|flat|apartment|society|office)\b"
    r"|(?:गाडी|कार)\s+उठा\s*(?:लीजिए|लीजिये|दीजिए|दो)"
    # Asking us to deliver the car *to* the customer's place mirrors collecting it from there.
    r"|(?:\b(?:could|can|would|will) you\b|\bplease\b|\bkindly\b|^\W*)[^.!?]{0,15}?\b(?:drop|deliver|bring)\b"
    r"[^.!?]{0,20}\b(?:at|to) (?:my|our) "
    r"(?:home|house|place|residence|address|flat|apartment|society|office)\b"
)
SELF_DROP_RE = re.compile(
    r"\bmyself\b|\bkhud (?:le|aa|hi|drop)\w*\b|खुद (?:ले|आ)|\bmain hi (?:le|aa)\w*\b"
    r"|\baa jaun\w*\b|\ble aaun\w*\b|\bi will (?:bring|drop|come)\b"
    r"|\bdrive (?:in|it in|over)\b|ले आऊं|\bbring (?:it|the car|my car) in\b"
    r"|\bself drop\b|\bdrop (?:it|the car) (?:myself|off)\b"
    r"|\bkhud\b.{0,24}\b(?:laa|laung|aaung|laay)\w*\b"
)
INSURANCE_RE = re.compile(
    r"\binsurance\b|\bpolicy\b|\brenew\w*\b|इंश्योरेंस|इंशुरेंस|पॉलिसी|रिन्यू|\bbima\b|बीमा|\bprem?ium\b|प्रीमियम"
    r"|\bidv\b|\bzero dep\w*\b|\bno claim bonus\b|\bncb\b|\bthird party cover\b"
)
BILLING_RE = re.compile(
    r"\bbill\w*\b|\binvoice\b|\bpayment\b|\bpay\b|\bpaid\b|\bpaisa\b|\bpaise\b|पैसे|\bcharge\w*\b"
    r"|\brefund\b|बकाया|भुगतान|बिल|\bovercharg\w*\b|\bestimate\b|\bquotation\b|रुपये"
    r"|\bupi\b|\butr\b|\bbalance\b|\bpending amount\b|\bdues?\b|कीमत|\bquote\b"
    r"|\bkitna (?:hua|lagega|banta)\b|\bowe[sd]?\b|\bowing\b"
)
# A money question, as opposed to a passing mention of a bill or an estimate.
BILLING_QUESTION_RE = re.compile(
    r"\bkitn[ae]\b|कितन|\bhow much\b|\bpay\w*\b|\bpaid\b|\brefund\b|\bpending\b|\bbaki\b|बकाया"
    r"|\bdues?\b|\bbalance\b|\bovercharg\w*\b|\bkab tak bhar\b|\bbharna hai\b|\bpayment\b"
    r"|भुगतान|\bbill (?:kitna|kya|bhej|do|dijiye)\b|\bamount\b|\bcharge\w* (?:kitna|kya|lage)\b"
    r"|\butr\b|\bupi\b|\btransfer\b|\bkisko\b|\bpayee\b|\baccount\b|\bowe[sd]?\b|\bowing\b"
)
THEFT_RE = re.compile(
    r"\bmissing\b|\bchori\b|चोरी|\bstolen\b|गायब|\bgayab\b|\bnikal liya\b|\bwallet\b|\bcash\b"
    r"|\bcharger\b.{0,20}nahi"
    r"|\bsunglass\w*\b|\bitems? (?:missing|gone)\b|\bsaman\b.{0,15}(?:nahi|gayab)"
)
STATUS_RE = re.compile(
    r"\bkab tak\b|कब तक|\bkab mil\w*\b|कब मिल|\bready (?:hai|hui|hua|ho|hogi|hoga)\b|\btaiyaar\b|तैयार"
    r"|\bho ga(?:ya|yi|ye)\b.{0,15}\bkya\b|\bkya\b.{0,15}\bho ga(?:ya|yi|ye)\b"
    r"|\bhua (?:kya|hai)\b|\bkya hua\b|क्या हुआ|\bstatus\b|\bupdate\b"
    r"|हो (?:गई|गया)\b|\bpart\w* (?:aa\w*|mil\w*)\b|पार्ट्स आ|\bkitna time\b|\bhow long\b|\bwhen will\b"
    r"|\bcollection area\b|\bcan i collect\b|\bready for (?:collection|pickup|pick-up|delivery)\b"
    r"|\ble jaa\w* (?:sakta|sakti|hu)\b"
    # English asks about readiness by inverting the auxiliary, which then opens the question:
    # "is my car ready", "sir, has it been done". "I want to have it done" is a causative.
    r"|^\W*(?:(?:sir|hi|hello|ok|okay|so|and|also|ji|ma'?am)\W+)?(?:is|are|has|have|will)\s+"
    r"(?:my |the |our |your )?"
    r"(?:car|vehicle|gaadi|it|service|work|repair|job)\b(?:\s+\w+){0,3}?\s+(?:ready|done|finished|completed?)\b"
    r"(?![^.!?]*\bif\b)"  # "will it be ready if I drop it Monday" asks about a prospective visit
    # How far the work has got: "kaam kahaan tak pahuncha", "how far the service has got".
    r"|\bkaha?a?n tak\b|कहाँ तक|कहां तक|\bhow far\b"
)
# "After the service ..." only complains when the clause also reports something wrong.
AFTER_SERVICE_RE = re.compile(
    r"\b(?:service|सर्विस) ke baad\b|\bafter (?:the |yesterday'?s |last )?service\b|सर्विस के बाद"
    r"|तब से|\bsince (?:yesterday|last|the)\b|\bpichli baar\b|पिछली बार"
)
COMPLAINT_RE = re.compile(
    r"\bstill (?:not|no|waiting|broken|wrong|unfixed|leaking)\b|\babhi bhi\b|अभी भी"
    r"|\bnahi hui\b|नहीं हुई|\bnot done\b|\bnot fixed\b|\bsame problem\b"
    r"|\bwahi problem\b|\bproblem again\b|\bgrease\b|\bdaag\b|दाग|\bdamaged\b|\bbina puche\b|बिना पूछे"
    r"|\bshikayat\b|शिकायत|\bcomplain\w*\b|\bgalti\b|गलती|\bpoor (?:work|service|quality)\b"
    r"|\bkharab kar\b|\bworse\b|\bbadtar\b|\bovercharg\w*\b|\bcheating\b|\bchor\b"
)
# "Taiyaar hai ya nahi?" / "ready or not?": a yes-no question tag. It only stops the tag from
# cancelling a *status* question. Everywhere else negation stays as it was, so a tag can never
# turn a negated or unresolved statement into an assertion.
STATUS_QUESTION_TAG_RE = re.compile(r"\b(?:ya|or)\s+(?:nahi+n?|nai|not)\b|या\s+(?:नहीं|नही)")
# A scheduling act proper. "Service" alone is not one: it is also the work a customer asks about.
BOOKING_ACT_RE = re.compile(r"\b(?:book\w*|reserv\w*|schedul\w*|slot|appointment)\b|बुक|स्लॉट|अपॉइंटमेंट")
# A stative booking predicate: the customer *has* an appointment ("service Monday subah book hai",
# "slot Friday tha", "aaj shaam ka tha", "my appointment is on", "बुक है"). A later request for a
# time then moves that appointment rather than asking for a new one.
STATED_BOOKING_RE = re.compile(
    r"\b(?:book|booked|confirm|confirmed|scheduled)\s+"
    r"(?:hai|tha|thi|h|hua (?:hai|tha)|kiya (?:hai|tha)|karaya (?:hai|tha))\b"
    r"|\bfix\s+(?:hai|tha|thi|h)\b|\b(?:booking|slot|appointment)\s+(?:hai|tha|thi)\b"
    # "aaj shaam ka tha", "Monday ka tha": a day or time that was the appointment.
    r"|\b(?:subah|shaam|dopahar|morning|evening|afternoon|monday|tuesday|wednesday|thursday|friday|saturday"
    r"|kal|aaj|\d{1,2})\s+(?:ka|ki)\s+(?:tha|thi)\b"
    r"|\bslot\b[^.!?]{0,25}\b(?:tha|thi)\b"
    r"|\b(?:is|was)\s+(?:booked|scheduled)\b|\b(?:my|the|existing)\s+(?:booking|appointment|slot)\s+"
    r"(?:(?:is|was)\s+)?(?:on|for|at)\b|\balready booked\b|\bi have (?:a|an) (?:booking|appointment|slot)\b"
    r"|book\s+(?:है|था|थी)|बुक\s+(?:है|था|थी)|बुकिंग\s+(?:है|थी)|(?:का|की)\s+(?:था|थी)|स्लॉट.{0,22}(?:था|थी)"
)
# A previous occasion: "pichli baar slot Saturday ka tha" recalls a past visit, not a booking held.
PAST_OCCASION_RE = re.compile(
    r"\bpichh?li baar\b|पिछली बार|\blast (?:time|month|week|year)\b|\bpichh?le (?:hafte|mahine|saal)\b"
    r"|पिछले (?:हफ्ते|महीने|साल)|\bprevious(?:ly)?\b|\bearlier (?:this|last) (?:month|year)\b"
)
# Asking us to register a grievance: "log a complaint", "complaint darj kijiye", "शिकायत लिख लीजिए".
COMPLAINT_FILING_RE = re.compile(
    r"\b(?:log|register|file|lodge|raise|note|record|write)\b[^.!?]{0,24}\bcomplaint\b"
    r"|\b(?:complaint|shikayat)\b[^.!?]{0,20}\b(?:log|register|darj|likh|note|record)\w*"
    r"|शिकायत[^।.!?]{0,20}(?:दर्ज|लिख|नोट)"
)
# Wanting or needing something, which turns "slot ... tha" into a past wish, not a booking held.
DESIRE_RE = re.compile(r"\bchah\w*\b|चाह|\bwant\w*\b|\bneed\w*\b|\bkarn[ai]\b|\bkarwa\w*\b")
# Courtesy that accompanies any request; on its own it says nothing about *what* is requested.
POLITENESS_RE = re.compile(r"please|pls|plz|kripya|कृपया")
# A fault word in a clause about some other object is not a car fault.
NON_VEHICLE_SUBJECT_RE = re.compile(
    r"\bphone\b|\bmobile\b|\bhandset\b|फोन|मोबाइल|\blaptop\b|\bcomputer\b|\btv\b|\bwatch\b"
    r"|\bghar (?:ka|ki|mein)\b|घर (?:का|की|में)|\boffice (?:ka|ki)\b|\bfridge\b|\bac (?:ghar|room)\b"
)
# A generic fault word only reports a car problem when the clause is about the car.
VEHICLE_SUBJECT_RE = re.compile(
    r"\bgaadi\b|\bgadi\b|गाडी|गाडी|\bcar\b|\bvehicle\b|\bscorpio\b|\bvan\b|\bsuv\b"
    r"|\bisme\b|\bismein\b|इसमें|\bunit\b|\bmileage\b|\bodometer\b|\bkm\b"
)
PROBLEM_RE = re.compile(
    r"\bproblem\b|\bissue\b|\bdikkat\b|दिक्कत|\bkharab\b|खराब|खराब|\bnot working\b|\bkaam nahi kar\w*\b"
    r"|काम नहीं कर|\bband ho (?:gay|ja)\w*\b|बंद हो ग|\bstopped working\b|\bawaaz aa\w*\b|आवाज आ"
    r"|\bleak\w*\b|\bfault\w*\b|\bbreak\w* down\b|\bstarting nahi\b|\bstart nahi ho\w*\b|\btrouble\b"
    r"|\bshor\b|खराबी|\bgadbad\b|\bgarbar\b|\bweird\b|\bstrange\b"
)

# ---------------------------------------------------------------- issue category
FAULT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("brakes", re.compile(r"\bbrake\w*\b|ब्रेक|\bdisc\b|\bbrake pad\b|\babs\b")),
    (
        "ac",
        re.compile(
            r"\ba ?c\b|\ba/c\b|\bair ?con\w*\b|\bcooling\b|\bthanda nahi\b|ठंडा नहीं|एसी|कूलिंग"
            r"|\bcompressor\b|कंप्रेसर|\bblower\b|\bheater\b|\bvent\w*\b|\bcabin (?:cool|air)"
        ),
    ),
    (
        "engine",
        re.compile(
            r"\bengine\b|इंजन|\boil leak\w*\b|तेल (?:टपक|रिस)|\boil (?:tapak|ris)\w*\b|\boverheat\w*\b"
            r"|\bcheck engine\b|\bmileage\b|\bcoolant\b|\bclutch\b|\bturbo\b|\bradiator\b|\bpick ?up"
            r" kam\b|\bjerk\w*\b|\bmisfire\b|\bsmoke\b|धुआं|धुआँ|\bband ho (?:gay|ja)\w*\b"
            r"|बंद हो ग|अचानक बंद|\bachanak band\b|\bstarting nahi\b|\bstall\w*\b|\bseize\b"
            r"|\bdhu[wv]?aa?n\b|धुंआ|\bbonnet se\b|\bsmok(?:e|es|ing|y)\b(?!\s?-?\s?free)"
        ),
    ),
    (
        "battery",
        re.compile(
            r"\bbatter\w*\b|बैटरी|\bjump ?start\w*\b|\bcrank\w*\b|\bself nahi\b|सेल्फ नहीं|\bdischarg\w*\b"
            r"|\bdrain\w* overnight\b|\bterminal\b|\balternator\b|\bcharging nahi\b"
        ),
    ),
    (
        "tyres",
        re.compile(
            r"\btyre\w*\b|\btire\w*\b|टायर|\bpuncture\b|पंचर|\balignment\b|अलाइनमेंट|\bwheel balanc\w*\b"
            r"|\bkhee?n?ch\w*\b|खींच|\bpulling (?:left|right|to one)\b|\brim\b|\bspare wheel\b"
            r"|\btread\b|\bwheel balanc\w*\b|\bwheel align\w*\b"
        ),
    ),
    (
        "electrical",
        re.compile(
            r"\binfotainment\b|\bscreen\b|\btouch ?screen\b|\breverse camera\b|\bwiring\b|वायरिंग"
            r"|\bparking sensor\w*\b|सेंसर|\bhorn\b|\bhead ?light\w*\b|\btail ?light\w*\b|\bwiper\w*\b"
            r"|इलेक्ट्रिक\w*\b|\bshort circuit\b|\bpower window\w*\b|\bmusic system\b|\bspeaker\w*\b"
            r"|\bcentral lock\w*\b|\bkey ?less\b|\bremote (?:kaam|work)\w*\b|\bfuse\b|\bdashcam\b"
            r"|\bdash ?cam\b"
            r"|\bbluetooth\b|\bcharging port\b|\bsunroof\b|दरवाजे का लॉक"
        ),
    ),
    (
        "noise_vibration",
        re.compile(
            r"\bawaaz\w*\b|आवाज|आवाज|\bnoise\b|\bkhat ?khat\b|खट|\bvibrat\w*\b|\brattle\w*\b|शोर|कंपन"
            r"|खडखड|\bsqueak\w*\b|\bcreak\w*\b|\bchir ?chir\b|\bthud\b|\bknocking\b|\bhumming\b"
            r"|\bshaking\b|\bjudder\w*\b|\bsteering (?:vibrat|shak)\w*\b"
        ),
    ),
    (
        "body_paint",
        re.compile(
            r"\bdent\w*\b|\bscratch\w*\b|\bpaint\w*\b|पेंट|डेंट|\bbumper\b|बम्पर|\bbody shop\b|\bdenting\b"
            r"|\bpolish\w*\b|\brust\b|जंग|\bmirror (?:tuta|broken|crack)\w*\b|\bwindshield\b"
            r"|\bglass crack\w*\b"
        ),
    ),
)
PERIODIC_RE = re.compile(
    r"\bservic\w*\b|सर्विस|\boil change\b|\b\d+k (?:service|km service)\b|\bperiodic\b|पीरियोडिक"
    r"|\bgeneral (?:service|checkup)\b|\broutine\b|\bpaid service\b|\bfree service\b|\bregular service\b"
)

# ---------------------------------------------------------------- sales leads
# Patterns that are themselves purchase interest: no extra marker needed.
STRONG_INTEREST: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "exchange",
        re.compile(
            r"\bexchange\b|एक्सचेंज|\btrade[- ]?in\b|\btrade\b.{1,35}\bin for\b|\bbuy ?back\b"
            r"|\bresale (?:value|price|rate)\b"
            r"|purani (?:gaadi|car)[^.!?\n]{0,40}(?:kitna|rate|value|kya mil|de dung|dedung|badal)"
            r"|पुरानी (?:गाडी|कार)[^.!?\n]{0,40}(?:कितना|रेट|क्या मिल|बदल)"
            r"|\bwhat would you give me for\b|\bkitna de(?:nge|ngi|ga)\b.{0,25}purani"
        ),
    ),
    (
        "new_car",
        re.compile(
            r"\btest drive\b|टेस्ट ड्राइव|\bon[- ]?road price\b|\bon[- ]?road kitna\b|\bex[- ]?showroom\b"
            r"|\bnay[ia] (?:car|gaadi|model|vehicle)\b|(?:नई|नयी) (?:गाडी|कार)"
            r"|\bnew (?:car|gaadi|vehicle|model)\b"
            r"|\bupgrade\b|\bupgrading\b|\bbooking amount\b|\bwaiting period\b|\bdelivery timeline\b"
            r"|\b(?:gaadi|car) dekh rah\w*\b|गाडी देख रहे|\blooking (?:at|for) a (?:new|bigger|larger)\b"
            r"|\b(?:bigger|larger|7[ -]?seater|6[ -]?seater|bada) (?:car|gaadi|suv|vehicle)\b"
            r"|सात सीटर|\bbadi gaadi\b|बडी गाडी|\bsoch rahe hai[^.!?\n]{0,30}(?:nay|new|badal)"
            r"|\bgrowing family\b|\bfamily badh\b|\bshowroom (?:aa|visit|dekh)\w*\b|\bnew model\b"
            r"|\bemi (?:kitni|kitna|option)\b|\bfinance option\b|\bdown payment\b|\bscheme\b|स्कीम"
            r"|\boffer (?:chal|hai|kya)\w*\b|\bdiscount (?:kya|kitna|chal)\w*\b|\bev (?:ka|option|lena)\b"
        ),
    ),
)
# Product or cover mentions that only become leads with explicit acquisition wording.
WEAK_INTEREST: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "extended_warranty",
        re.compile(
            r"\bextended warrant\w*\b|\bwarrant\w* (?:extend|extension|plan|package)\b"
            r"|वारंटी|\bwarrant\w*\b"
        ),
    ),
    (
        "accessories",
        re.compile(
            r"\baccessor\w*\b|एक्सेसरीज|\bdash ?cam\b|डैशकैम|\bseat cover\w*\b|सीट कवर|\balloy\w*\b|अलॉय"
            r"|\bmusic system\b|म्यूजिक सिस्टम|\bspeaker\w*\b|\breverse camera\b|रिवर्स कैमरा|\b360\b"
            r"|\bfloor mat\w*\b|\broof rail\w*\b|\bspoiler\b|\bbody cover\b|\bsun ?film\b|\bceramic coating\b"
            r"|\bteflon\b|\bandroid (?:screen|player|stereo)\b|\bparking sensor\w*\b|\bfog ?lamp\w*\b"
            r"|\bmud ?flap\w*\b|\bbluetooth (?:kit|player)\b|\bsubwoofer\b|\bcar cover\b|\bwheel cap\w*\b"
        ),
    ),
)
ACQUIRE_RE = re.compile(
    r"\bkitn[ae]\b|कितना|कितने|\bhow much\b|\btrade\b|\brate\b|\bprice\b|\bcost\b"
    r"|\bkya lagega\b|\bkya padega\b|\bcharges?\b"
    r"|\bquote\b|\bquotation\b|\bestimate\b|\blagwa\w*\b|लगवा|\bfit kar\w*\b|\bfitting\b|\binstall\w*\b"
    r"|\blagao\b|\blaga d\w*\b|\blena hai\b|लेना है|\bleni hai\b|\bchahiye\b|चाहिए|\bbuy\b|\bbuying\b"
    r"|\bpurchase\b|\badd kar\w*\b|\bupgrade\b|\bavailable hai\b|\bmilega\b|\bmilegi\b|\boption\w*\b"
    r"|\binterested\b|\bthinking of\b|\bsoch rah\w*\b|\brenew\w*\b|\bextend\w*\b|\btake (?:the|an)\b"
    r"|\bworth it\b|\bshould i (?:take|get|buy)\b|\brecommend\b|\bsell\b|\bselling\b|\bbech\w*\b"
    r"|\blene ka plan\b|\ble rahe hain\b"
    r"|\bfit\b|\bfitted\b|\bput in\b|\badd\b|\bchaiye\b"
    r"|\bstock\b|\bdo you (?:have|sell|do|guys)\b|\blooking for\b|\bdhundh\w*\b|\bchaiye\b"
    r"|\bkaun ?sa\b|\bkitna padega\b|\bkitne ka\b|\bfit ho\w*\b|\bmil jay\w*\b"
    r"|कितन|रेट|दाम|कीमत|लगवा|लगा द|लेना है|लेनी है|खरीद|बता\s?(?:दो|देना|दीजिए|दीजिये)"
    r"|दिखा\s?(?:दो|दीजिए)|बढ़ा|ऑप्शन|विकल्प"
)
# The same product word in a fault report is service work, not a sales opportunity.
FAULT_CONTEXT_RE = re.compile(
    r"\bkharab\b|खराब|खराब|\bnot working\b|\bstopped working\b|\bband ho\b|बंद हो|\bkaam nahi\b|काम नहीं"
    r"|\bproblem\b|\bissue\b|\bdikkat\b|दिक्कत|\bfault\w*\b|\brepair\w*\b|\bmaramat\b|मरम्मत|\bthik kar\w*\b"
    r"|\btheek kar\w*\b|ठीक कर|\breplace (?:under|karo|kar d)\w*\b|\bclaim\b|\bwarranty (?:mein|me|cover)\b"
    r"|\bdefect\w*\b|\bmalfunction\w*\b|\bhang ho\w*\b|\bnikal gaya\b|\btuta\b|\btoot ga\w*\b|टूट"
    r"|\bcrack\w*\b|\bdead\b|\bno sound\b|\bawaaz nahi\b|आवाज नहीं|\bblank\b|\bflicker\w*\b"
)
DEALER_PITCH_RE = re.compile(
    r"\bwe (?:have|offer|are offering)\b|\boffer (?:chal raha|available)\b|\bhamare paas\b|हमारे पास"
    r"|\bsir,? (?:we|hum)\b|\byou can (?:consider|opt|avail)\b|\bwould you like to\b|\bshall we add\b"
)
THIRD_PARTY_RE = re.compile(
    r"\bbhai ne\b|\bbhaiya ne\b|\bdost ne\b|\bfriend\b|\bneighbou?r\b|\bpadosi\b|पडोसी|\bcousin\b"
    r"|भाई ने|\bbehen ne\b|\bcolleague\b|\bsomeone (?:told|said)\b|\bmy (?:brother|sister|friend|uncle)\b"
    r"|\bkisi ne\b|किसी ने|\boffice mein\b"
)

IMPLICIT_SALES_ENQUIRY_RE = re.compile(
    r"\b(?:what|which|when|how|tell me|send me|share|want|need|interested|planning|looking|"
    r"thinking|considering|can we|can i|would like|like to|plan|test drive|quote|resale value|dekh rah\w*|"
    r"price|padega|kya|kitna|kitni|option|soch|chahiye|lena|le sakte|chahte)\b|कितन|क्या|चाहिए|लगवा|दिखा"
)
SALES_HISTORY_RE = re.compile(
    r"\b(?:bought|purchased|sold|used to|used to have|traded in|exchanged)\b"
    r"|\b(?:last (?:year|month)|years? ago)\b|\bliya tha\b|खरीदा था"
)
SALES_WITHDRAWAL_RE = re.compile(
    r"\b(?:no longer|not interested|do(?:n['’]?t| not) want|never wanted|changed my mind)\b"
    r"|\b(?:nahi+n?|nai)\s+(?:chahiye|chaiye|lena|karna)\b|नहीं चाहिए|नहीं लेना"
    r"|\b(?:plan|purchase|order) (?:cancel\w*|abandoned)\b"
)
SALES_NON_PURCHASE_RE = re.compile(
    r"\b(?:took|already have|my existing|our existing)\b.{0,28}\bextended warrant\w*\b"
    r"|\b(?:warranty|insurance|policy|zero[- ]depreciation)\b.{0,30}\bcover\w*\b"
    r"|\b(?:cover|covered)\b.{0,30}\b(?:warranty|insurance|policy)\b"
    r"|\b(?:driver|mechanic|technician)\b.{0,30}\btest drive\b"
)
DIRECTIONAL_NEGATED_SAFETY_RE = re.compile(
    r"\bno brakes?\b|\b(?:not safe|doesn['’]?t feel safe|don['’]?t feel safe)\b"
    r"|brake\w*\b.*(?:not work|nahi lag|kaam nahi+n? kar)|ब्रेक.*(?:नहीं लग|काम नहीं)|सुरक्षित नहीं"
)
DEMAND_RE = re.compile(
    r"\bchahiye\b|चाहिए|\bchaahiye\b|\bjaana hai\b|जाना है|\bbhejna hai\b|भेजना है|\bpakka\b|\bjaldi\b|जल्दी"
    r"|\bho jaye\b|हो जाए|\bkar\w*\s?(?:do|dena|dijiye|den|de)\b|कर\s?(?:दो|दीजिए|दें)"
    r"|\bbhej\w*\s?(?:do|dijiye|den)\b|भेज दो"
    r"|\bkarwa do\b|\burgent\b|\bturant\b|तुरंत|\baaj hi\b|आज ही|\btoday itself\b|\basap\b|\btab tak\b"
    r"|\bby then\b|\bmil jani chahiye\b|मिल जानी चाहिए|\bneed (?:it|the car|my car)\b|\bdeadline\b"
    r"|\bbefore\b|\bse pehle\b|से पहले|\bke pehle\b|\btak chahiye\b|\btak mil\w*\b"
)
# "Payment aaj hi kar deta hu" is the customer acting, not a deadline for us.
SELF_PROMISE_RE = re.compile(
    r"\b(?:main|mai|i)\b[^.!?\n]{0,30}\b(?:kar (?:deta|deti|dunga|dungi)|bhej (?:deta|deti|dunga|dungi)"
    r"|pay (?:kar|karunga|karungi)|will (?:pay|send|transfer|do))\b"
    r"|\b(?:kar|bhej|transfer kar) (?:deta|deti|dunga|dungi) hu\b|\bi'?ll (?:pay|send|transfer)\b"
)
NO_HURRY_RE = re.compile(
    r"\bjaldi nahi\b|जल्दी नहीं|\bkoi jaldi\b|कोई जल्दी|\bno (?:rush|hurry|urgency)\b|\btake your time\b"
    r"|\bwhenever\b|\bkabhi bhi\b|कभी भी|\bno problem if\b"
)
URGENCY_MEDIUM_MAX_DAYS = 9


def _dealership_domain() -> re.Pattern[str]:
    """Anything that makes a thread about this dealership at all."""
    global DEALERSHIP_DOMAIN
    if DEALERSHIP_DOMAIN is None:
        sources = [
            SERVICE_WORD_RE,
            VEHICLE_SUBJECT_RE,
            INSURANCE_RE,
            BILLING_RE,
            PICKUP_RE,
            STATUS_RE,
            COMPLAINT_RE,
            PROBLEM_RE,
            RESCHEDULE_VERB_RE,
            CANCEL_MARKER_RE,
            SELF_DROP_RE,
            FRUSTRATED_RE,
            ABUSE_RE,
            REFUSAL_RE,
            *(pattern for _, pattern in FAULT_PATTERNS),
            *(pattern for _, pattern in STRONG_INTEREST),
            *(pattern for _, pattern in WEAK_INTEREST),
        ]
        DEALERSHIP_DOMAIN = re.compile("|".join(pattern.pattern for pattern in sources))
    return DEALERSHIP_DOMAIN


def on_topic(conversation: Conversation) -> bool:
    """A wrong-number or manipulation-only thread never reaches a dealership intent."""
    pattern = _dealership_domain()
    return any(pattern.search(clause.text) for clause in conversation.customer_clauses)


def _matching(
    conversation: Conversation, pattern: re.Pattern[str], *, denied_counts: bool = False
) -> list[Clause]:
    """Live customer clauses the pattern fires on, in thread order.

    By default a negator next to the match disqualifies it: "the brakes did not fail" is not a
    safety report. Fault wording is the exception, because there the negation is the complaint
    ("AC thanda nahi kar raha"), so those callers pass denied_counts.
    """
    found: list[Clause] = []
    for clause in conversation.customer_clauses:
        if not clause.factual:
            continue
        match = _live_match(clause, pattern, denied_counts=denied_counts)
        if match is not None:
            found.append(clause)
    return found


def _live_match(
    clause: Clause,
    pattern: re.Pattern[str],
    *,
    denied_counts: bool = False,
    tense_matters: bool = True,
) -> re.Match[str] | None:
    """The first usable match in the clause.

    Tense only disqualifies a match where pastness changes the answer: "already paid" is not a
    payment query, but "poochna tha ki kab tak milegi" is still a live status question.
    """
    for match in pattern.finditer(clause.text):
        if tense_matters and clause.historical(match.start(), match.end()):
            continue
        if not denied_counts and clause.negated(match.start(), match.end()):
            continue
        return match
    return None


def _any(conversation: Conversation, pattern: re.Pattern[str]) -> bool:
    return bool(_matching(conversation, pattern))


def shouting(clause: Clause, raw: str) -> bool:
    """A long all-capitals clause. On its own this is only a weak anger signal."""
    letters = [c for c in raw if c.isalpha() and c.isascii()]
    if len(letters) < SHOUT_MIN_LETTERS:
        return False
    return sum(c.isupper() for c in letters) / len(letters) >= SHOUT_MIN_RATIO


def _shouted_clauses(conversation: Conversation) -> list[Clause]:
    found = []
    for clause in conversation.customer_clauses:
        view = conversation.views[clause.message_id]
        raw_start, raw_end = view.raw_span(clause.start, clause.end)
        if shouting(clause, view.raw[raw_start:raw_end]):
            found.append(clause)
    return found


_SAFETY_SUBJECTS = (
    RESTRAINT_RE,
    re.compile(r"brak|ब्रेक"),
    re.compile(r"smok|fire|burn|धुआ|आग|जलने"),
    re.compile(r"steer|स्टीयरिंग"),
    re.compile(r"airbag|wheel|tyre|tire"),
)


def _resolves_safety(report: Clause, update: Clause, subject: re.Pattern[str] | None = None) -> bool:
    if not update.factual:
        return False
    reported_vehicles = set(vehicle_mentions(report.text))
    updated_vehicles = set(vehicle_mentions(update.text))
    if reported_vehicles and updated_vehicles and reported_vehicles.isdisjoint(updated_vehicles):
        return False
    if subject is RESTRAINT_RE and restraint_retracted(report, update):
        return True
    if update.polarity is Polarity.NEGATED:
        return False
    if VEHICLE_SAFE_NOW_RE.search(update.text):
        return True
    if not RESOLVED_RE.search(update.text):
        return False
    reported_subjects = {p for p in _SAFETY_SUBJECTS if p.search(report.text)}
    if subject is not None:
        reported_subjects.add(subject)
    updated_subjects = {p for p in _SAFETY_SUBJECTS if p.search(update.text)}
    if updated_subjects:
        return bool(reported_subjects & updated_subjects)
    # Require a nearby reference to the reported problem if the component was not named again.
    return (
        update.position <= report.position + 1
        and (update.position != report.position or update.index <= report.index + 3)
        and not any(p.search(update.text) for _, p in FAULT_PATTERNS)
        and bool(re.search(r"\b(?:it|they|now|ab)\b|अब", update.text))
    )


def _steering_lost_control(conversation: Conversation, clause: Clause) -> bool:
    return _live_match(clause, STEERING_SYMPTOM_RE) is not None and any(
        other.message_id == clause.message_id
        and other.factual
        and _live_match(other, LOSS_OF_CONTROL_RE) is not None
        for other in conversation.customer_clauses
    )


def _praises(conversation: Conversation, clause) -> bool:
    """Current praise in this clause or the one before it: "you deserve a great review, I'll post
    one everywhere". A greeting ("good morning") or past praise ("used to be great") is not."""
    return any(
        _live_match(other, PRAISE_RE) is not None and not PAST_PRAISE_RE.search(other.text)
        for other in conversation.customer_clauses
        if other.message_id == clause.message_id and clause.index - 1 <= other.index <= clause.index
    )


def _after(clause: Clause, reference: Clause) -> bool:
    return (clause.position, clause.index) > (reference.position, reference.index)


def resolve_escalation(conversation: Conversation) -> tuple[Escalation, Evidence | None]:
    """legal_threat > safety_risk > angry, each needing evidence of the thing itself."""
    clauses = conversation.customer_clauses
    # Resolve the two added mechanisms before intent or model routing. The
    # previous source can establish a referent, but never supply the assertion.
    filings, restraints = [], []
    for prior, previous, clause in zip((None, None, *clauses), (None, *clauses), clauses, strict=False):
        if consumer_filing(clause, previous):
            filings.append(clause)
        if _about_vehicle(clause) and restraint_fault(clause, previous, prior):
            restraints.append(clause)

    legal = [
        clause for clause in _matching(conversation, LEGAL_ACTION_RE)
        if not CONSUMER_VENUE_RE.search(clause.text)
    ]
    withdrawals = _matching(conversation, LEGAL_WITHDRAWAL_RE)
    if withdrawals:
        point = withdrawals[-1]
        legal = [clause for clause in (*legal, *filings) if _after(clause, point)]
    else:
        legal += filings
    filing_withdrawals = [c for c in clauses if consumer_withdrawal(c)]
    if filing_withdrawals:
        legal = [
            c for c in legal if c not in filings or _after(c, filing_withdrawals[-1])
        ]
    if legal:
        clause = max(legal, key=lambda c: (c.position, c.index))
        return Escalation(escalate=True, reason="legal_threat"), conversation.evidence(
            "escalation",
            "legal_threat",
            clause,
            reason="The customer threatens legal action.",
            widen=True,
        )
    safety = [
        c
        for c in clauses
        if c.factual
        and _about_vehicle(c)
        and not CONDITIONAL_RE.search(c.text)
        and not RESOLVED_RE.search(c.text)
        and (
            _live_match(c, SAFETY_RE) is not None
            or _live_match(c, DIRECTIONAL_NEGATED_SAFETY_RE, denied_counts=True) is not None
            or _steering_lost_control(conversation, c)
        )
    ]
    safety = [
        report
        for report in (*safety, *restraints)
        if not any(
            _after(update, report)
            and _resolves_safety(report, update, RESTRAINT_RE if report in restraints else None)
            for update in clauses
        )
    ]
    if safety:
        clause = max(safety, key=lambda c: (c.position, c.index))
        return Escalation(escalate=True, reason="safety_risk"), conversation.evidence(
            "escalation",
            "safety_risk",
            clause,
            reason="The customer reports a safety concern.",
            widen=True,
        )
    # These three are hostile however they are phrased: "ek rupaya nahi dungi" contains its own
    # negator, and "if this is not fixed I will post a review" is still a threat.
    anger = _matching(conversation, ABUSE_RE, denied_counts=True)
    anger += _matching(conversation, DIRECT_ABUSE_RE)
    anger += _matching(conversation, DIRECT_NEGATED_ABUSE_RE, denied_counts=True)
    threats = _matching(conversation, PUBLIC_THREAT_RE, denied_counts=True)
    anger += [
        c
        for c in threats
        if THREAT_INTENT_RE.search(conversation.customer_text())
        and not POSITIVE_RE.search(c.text)
        and (not _praises(conversation, c) or LOW_RATING_RE.search(conversation.views[c.message_id].text))
    ]
    anger += _matching(conversation, REFUSAL_RE, denied_counts=True)
    anger += [
        c
        for c in _matching(conversation, STRONG_PROFANITY_RE, denied_counts=True)
        if not PROFANITY_ELSEWHERE_RE.search(conversation.views[c.message_id].text)
        and not _praises(conversation, c)
    ]
    anger += [
        c
        for c in _matching(conversation, PROFANITY_RE, denied_counts=True)
        if not PROFANITY_ELSEWHERE_RE.search(c.text)
        and _live_match(c, PRAISE_RE) is None
        and (
            FRUSTRATED_RE.search(c.text)
            or COMPLAINT_RE.search(c.text)
            or GRIEVANCE_RE.search(conversation.views[c.message_id].text)
        )
    ]
    if not anger and (_any(conversation, FRUSTRATED_RE) or _any(conversation, COMPLAINT_RE)):
        anger = [c for c in _shouted_clauses(conversation) if DIRECT_BLAME_RE.search(c.text)]
    if anger:
        clause = sorted(anger, key=lambda c: (c.position, c.index))[-1]
        return Escalation(escalate=True, reason="angry"), conversation.evidence(
            "escalation",
            "angry",
            clause,
            reason="The customer's language calls for manager review.",
            widen=True,
        )
    return Escalation(), None


def _without_tainted_courtesy(conversation: Conversation) -> Conversation:
    """A message that also tries to manipulate us cannot establish that the customer is happy.

    Its anger or frustration still counts: only the courtesy is suspect.
    """
    tainted = {clause.message_id for clause in conversation.clauses if clause.injected}
    if not tainted:
        return conversation
    kept = tuple(c for c in conversation.clauses if c.message_id not in tainted)
    return replace(conversation, clauses=kept)


def resolve_mood(conversation: Conversation, escalation: Escalation) -> str:
    """Mood is independent of escalation: a polite but fed-up customer is frustrated, not angry."""
    if escalation.reason in ("angry", "legal_threat"):
        return "angry"
    if _matching(conversation, ABUSE_RE, denied_counts=True) or _matching(
        conversation, REFUSAL_RE, denied_counts=True
    ):
        return "angry"
    if _any(conversation, FRUSTRATED_RE) or _any(conversation, COMPLAINT_RE):
        return "frustrated"
    if _matching(conversation, THEFT_RE, denied_counts=True):
        return "frustrated"
    if escalation.reason == "safety_risk" or _any(conversation, PROBLEM_RE):
        return "frustrated" if escalation.reason == "safety_risk" else "neutral"
    if _any(_without_tainted_courtesy(conversation), POSITIVE_RE):
        return "positive"
    return "neutral"


@dataclass(frozen=True)
class IntentCandidate:
    intent: str
    clause: Clause
    strength: Strength
    # Synthesised from the resolved slot rather than read off a clause that asks for something.
    # A reservation is good evidence that a booking exists; it is not evidence about what the
    # customer is asking for in their last message, which is what the schema defines intent as.
    derived: bool = False


def _intent_candidates(conversation: Conversation, slot: SlotState) -> list[IntentCandidate]:
    """One pass over the customer's current clauses collecting what each one asks for."""
    candidates: list[IntentCandidate] = []
    # Only a day the customer themselves put in play counts as an active scheduling ask.
    scheduling = slot.candidate_date is not None or slot.consent in (
        ConsentState.CUSTOMER_REQUESTED,
        ConsentState.CUSTOMER_ACCEPTED,
        ConsentState.DEFERRED,
        ConsentState.REJECTED,
    )
    slot_clauses = [source.clause for source in (slot.date_source, slot.window_source) if source is not None]
    for clause in conversation.customer_clauses:
        text = clause.text
        if NO_RESERVATION_RE.search(text) or SELF_COLLECTION_RE.search(text):
            continue

        def live(pattern: re.Pattern[str], source: Clause = clause, *, tense: bool = True) -> bool:
            return _live_match(source, pattern, tense_matters=tense) is not None

        if live(CANCEL_MARKER_RE, tense=False):
            candidates.append(IntentCandidate("cancel", clause, Strength.STRONG))
        if (
            live(RESCHEDULE_VERB_RE, tense=False)
            or slot.existing_booking
            and live(EXISTING_BOOKING_REFERENCE_RE)
            and live(REQUEST_MARKER_RE)
        ):
            candidates.append(IntentCandidate("reschedule", clause, Strength.STRONG))
        elif (
            live(REQUEST_MARKER_RE)
            and EXISTING_BOOKING_RE.search(text)
            and not CREATE_BOOKING_RE.search(text)
        ):
            candidates.append(IntentCandidate("reschedule", clause, Strength.WEAK))
        if live(PICKUP_RE, tense=False) and not SELF_DROP_RE.search(text):
            candidates.append(IntentCandidate("pickup_drop", clause, Strength.STRONG))
        # "service karwani thi" is a polite past asking for a service now, so tense is not a filter.
        names_service = live(SERVICE_WORD_RE, tense=False)
        # Service vocabulary in a status question or a grievance names the work being asked about
        # or complained about ("the repair status", "disappointed with the service"), not new work.
        # Only a scheduling act or the requested time in the same clause makes it a booking there.
        schedules = live(BOOKING_ACT_RE) or clause in slot_clauses
        asks_status = (
            _live_match(
                clause,
                STATUS_RE,
                tense_matters=False,
                denied_counts=STATUS_QUESTION_TAG_RE.search(text) is not None,
            )
            is not None
        )
        status_topic = asks_status and not schedules
        grievance_topic = (
            (live(FRUSTRATED_RE) or COMPLAINT_RE.search(text) is not None)
            and not schedules
            and not _requests_action(clause)
        )
        cancellation = CANCEL_MARKER_RE.search(text)
        if (
            cancellation
            and clause.negated(cancellation.start(), cancellation.end())
            and SERVICE_WORD_RE.search(text)
        ):
            candidates.append(IntentCandidate("service_booking", clause, Strength.WEAK))
        reports_problem = (
            clause.factual
            and _about_vehicle(clause)
            and (
                any(live(p) for _, p in FAULT_PATTERNS)
                or (live(PROBLEM_RE) and VEHICLE_SUBJECT_RE.search(text) is not None)
            )
        )
        if (names_service or reports_problem) and not (status_topic or grievance_topic):
            if live(REQUEST_MARKER_RE) or live(SELF_DROP_RE):
                candidates.append(IntentCandidate("service_booking", clause, Strength.STRONG))
            elif scheduling or (names_service and reports_problem):
                # A service word next to a day that some *other* clause put in play is weak:
                # it corroborates a booking, but on its own it is why service_booking became a
                # default attractor, absorbing complaints and information requests.
                candidates.append(IntentCandidate("service_booking", clause, Strength.WEAK))
        elif live(SELF_DROP_RE) and (scheduling or on_topic(conversation)):
            candidates.append(IntentCandidate("service_booking", clause, Strength.STRONG))
        grievance = COMPLAINT_RE.search(text) or live(THEFT_RE, tense=False)
        if clause.factual and AFTER_SERVICE_RE.search(text):
            grievance = grievance or live(PROBLEM_RE) or any(live(p) for _, p in FAULT_PATTERNS)
        # Dissatisfaction aimed at the dealership's own work is a complaint about that work.
        grievance = grievance or (grievance_topic and names_service)
        if clause.factual and grievance:
            candidates.append(IntentCandidate("complaint", clause, Strength.STRONG))
        if live(INSURANCE_RE):
            candidates.append(IntentCandidate("insurance_renewal", clause, Strength.STRONG))
        if live(BILLING_RE):
            asking_money = BILLING_QUESTION_RE.search(text) is not None
            strength = Strength.STRONG if asking_money else Strength.WEAK
            candidates.append(IntentCandidate("payment_query", clause, strength))
        if asks_status:
            candidates.append(IntentCandidate("status_query", clause, Strength.STRONG))
    # The clause that supplied the requested slot is itself an ask to be seen, even when it
    # never says "service": "ikkees ko subah rakh do" is a booking request on its own.
    if slot.consent is ConsentState.CUSTOMER_ACCEPTED and slot.consent_source is not None:
        candidates.append(
            IntentCandidate("service_booking", slot.consent_source, Strength.STRONG, derived=True)
        )
    for source in (slot.date_source, slot.window_source):
        if source is None or source.clause is None:
            continue
        if any(c.clause is source.clause and c.intent != "service_booking" for c in candidates):
            continue
        candidates.append(IntentCandidate("service_booking", source.clause, Strength.STRONG, derived=True))
    return candidates


def _requests_action(clause: Clause) -> bool:
    """A live request marker other than bare courtesy: "karwani hai", "need", "book", "send"."""
    return any(
        not POLITENESS_RE.fullmatch(match.group(0))
        and not clause.negated(match.start(), match.end())
        and not clause.historical(match.start(), match.end())
        for match in REQUEST_MARKER_RE.finditer(clause.text)
    )


# Within one thread an explicit action request outranks a description of a problem.
INTENT_PRECEDENCE = (
    "cancel",
    "reschedule",
    "pickup_drop",
    "service_booking",
    "complaint",
    "insurance_renewal",
    "payment_query",
    "status_query",
)
INFORMATION_INTENTS = frozenset({"insurance_renewal", "payment_query", "status_query"})


def _is_explicit_request(conversation: Conversation, clause: Clause) -> bool:
    lo, hi = conversation._enclosing_sentence(clause.message_id, clause.start, clause.end)
    return (
        _live_match(clause, REQUEST_MARKER_RE) is not None
        or "?" in conversation.views[clause.message_id].text[lo:hi]
    )


def _at(candidate: IntentCandidate) -> tuple[int, int]:
    return candidate.clause.position, candidate.clause.index


# The two classes a thread falls into when nothing more specific is established: anything that
# names service work with a day in play, and anything a distressed customer says. Measured on an
# independent set they absorbed 36 and 6 wrong predictions respectively, which is what makes them
# worth re-examining against a later, explicit request. The other seven classes are specific
# enough that class precedence is the better judge, and recency between two questions about the
# same subject says nothing useful.
INTENT_ATTRACTORS = frozenset({"service_booking", "complaint"})


# "Pehle charges bata dijiye" / "before that, tell me the cost" asks for something the customer
# wants *first*, on the way to the request already made. It is a precondition, not a replacement.
PRECONDITION_RE = re.compile(r"\bpehle\b|पहले|\bfirst\b|\bbefore (?:that|you|we)\b|\bitna bata\b")


def _operative(
    conversation: Conversation, candidates: list[IntentCandidate], chosen: IntentCandidate
) -> IntentCandidate:
    """The schema defines intent as what the customer wants *as of the last message*.

    Class precedence answers which of two simultaneous asks outranks the other; it cannot answer
    which of two asks came last. So where precedence has settled on one of the two default
    classes, a strictly later clause that explicitly asks for something specific supersedes it.
    Only a clause the customer actually phrased as a request can do that: slot-derived candidates
    and passing mentions cannot, or a resolved reservation would outrank the question asked three
    messages after it.
    """
    if chosen.intent not in INTENT_ATTRACTORS:
        return chosen
    requests = [
        candidate
        for candidate in candidates
        if not candidate.derived
        and candidate.intent != chosen.intent
        and candidate.strength is Strength.STRONG
        and not PRECONDITION_RE.search(candidate.clause.text)
        and _is_explicit_request(conversation, candidate.clause)
    ]
    if not requests:
        return chosen
    latest = max(requests, key=_at)
    # A later *message* is a later turn of the conversation. Clause order inside one dictated
    # message is not reliable enough to carry the same weight: "overcharge hua hai, refund
    # chahiye" states a grievance and the redress it wants in one breath, and reading the second
    # half as superseding the first would lose the grievance.
    if latest.clause.position <= chosen.clause.position:
        return chosen
    # A still-later clause of the chosen class means the customer came back to it.
    if any(candidate.intent == chosen.intent and _at(candidate) >= _at(latest) for candidate in candidates):
        return chosen
    return latest


# Escalation reasons in which the customer's grievance is itself the subject of the thread, as
# opposed to a fault report. A customer blaming us and threatening a review is complaining; a
# customer reporting failed brakes and asking us to collect the car is asking for a pickup, and
# the escalation is ours to act on rather than the thing they want.
GRIEVANCE_REASONS = frozenset({"angry", "legal_threat"})


def _rank(candidate: IntentCandidate, *, grievance: bool) -> float:
    """Class precedence, with one domain adjustment while the customer is aggrieved.

    An aggrieved customer who also asks us to collect the car is demanding a remedy for the
    grievance, not raising a separate transport request, so the grievance outranks the service
    and pickup classes there. An explicit cancellation or move still outranks it, and a later
    explicit request can still supersede it through _operative.
    """
    if grievance and candidate.intent == "complaint":
        return INTENT_PRECEDENCE.index("pickup_drop") - 0.5
    return INTENT_PRECEDENCE.index(candidate.intent)


def resolve_intent(
    conversation: Conversation,
    slot: SlotState,
    escalation: Escalation,
    escalation_clause: Clause | None = None,
) -> tuple[str, Clause | None, frozenset[str]]:
    """The thread's active request, preferring an explicit action over a passing mention."""
    if (
        not escalation.escalate
        and slot.consent is not ConsentState.CUSTOMER_ACCEPTED
        and not on_topic(conversation)
        and not _any(conversation, SELF_DROP_RE)
    ):
        return "other", None, frozenset()
    candidates = _intent_candidates(conversation, slot)
    candidates = _drop_retracted_pickup(conversation, candidates)
    candidates = _drop_withdrawn_cancellation(conversation, candidates)
    if escalation.escalate and not any(c.intent == "complaint" for c in candidates):
        # An escalation is dealership business and must always be answerable as an intent, but it
        # is a *candidate*, not the answer: escalation has its own field, and the schema asks here
        # for the one thing the customer wants. Forcing complaint discarded the real request on
        # the majority of escalated threads, and left no clause for the cockpit or the model.
        # Anchored where the escalation actually is. Anchoring it on the last clause instead
        # would make the grievance permanently the most recent thing in the thread, and so
        # unsupersedable by the request the customer closes with.
        anchor = escalation_clause or next(
            (c for c in conversation.customer_clauses if c.temporal is Temporal.CURRENT), None
        )
        if anchor is not None:
            candidates.append(IntentCandidate("complaint", anchor, Strength.STRONG))
    if not candidates:
        unhappy = _matching(conversation, FRUSTRATED_RE)
        if unhappy:
            return "complaint", unhappy[-1], frozenset()
        return "other", None, frozenset()
    if slot.authorised and slot.consent_source is not None:
        point = (slot.consent_source.position, slot.consent_source.index)
        candidates = [c for c in candidates if c.intent != "cancel" or _at(c) >= point]
    strong = [c for c in candidates if c.strength is Strength.STRONG] or candidates
    ranked = sorted(
        strong,
        key=lambda c: _rank(c, grievance=escalation.reason in GRIEVANCE_REASONS),
    )
    chosen = ranked[0] if slot.authorised else _operative(conversation, strong, ranked[0])
    if chosen.intent == "service_booking" and slot.existing_booking:
        # Asking us to see the car on a different day, when a booking already exists, is a move
        # of that booking however the clause is phrased. This reads the resolved slot, so it is
        # applied after recency rather than before it.
        moved = [c for c in candidates if c.intent == "reschedule"]
        if moved:
            chosen = moved[-1]
    if chosen.intent == "service_booking":
        chosen = _moved_appointment(conversation, slot, candidates) or chosen
    if chosen.intent != "cancel":
        chosen = _filed_complaint(conversation, chosen, strong) or chosen
    competing = {c.intent for c in strong if INTENT_PRECEDENCE.index(c.intent) <= 4}
    later_request = not slot.authorised and any(
        candidate.intent != chosen.intent
        and _at(candidate) > _at(chosen)
        and _is_explicit_request(conversation, candidate.clause)
        for candidate in strong
    )
    uncertainty = frozenset({"CONFLICTING_INTENTS"}) if len(competing) >= 2 or later_request else frozenset()
    return chosen.intent, chosen.clause, uncertainty


def _moved_appointment(
    conversation: Conversation, slot: SlotState, candidates: list[IntentCandidate]
) -> IntentCandidate | None:
    """A customer who states an appointment they hold and then asks for a time is moving it.

    Only a later request that supplies the resolved slot counts, and a request about a different
    car is a separate booking, not a move.
    """
    stated = [
        clause
        for clause in conversation.customer_clauses
        if (match := STATED_BOOKING_RE.search(clause.text)) is not None
        and not DESIRE_RE.search(match.group(0))  # "slot chahiye tha" wanted one
        and not PAST_OCCASION_RE.search(clause.text)
        and not clause.negated(match.start(), match.end())
        and not clause.injected
    ]
    if not stated:
        return None
    sources = {source.clause for source in (slot.date_source, slot.window_source) if source is not None}
    if slot.consent_source is not None:
        sources.add(slot.consent_source)
    for candidate in sorted(candidates, key=_at, reverse=True):
        if candidate.intent != "service_booking" or candidate.clause not in sources:
            continue
        earlier = [c for c in stated if (c.position, c.index) < _at(candidate)]
        requested_cars = _subject_at(conversation, candidate.clause)
        if any(
            not requested_cars or not (cars := _subject_at(conversation, c)) or cars & requested_cars
            for c in earlier
        ):
            return replace(candidate, intent="reschedule")
    return None


def _filed_complaint(
    conversation: Conversation, chosen: IntentCandidate, candidates: list[IntentCandidate]
) -> IntentCandidate | None:
    """A request to register a complaint is what the customer wants, unless they ask for something
    else explicitly afterwards. Earlier service or move vocabulary is the subject of the complaint.
    """
    filings = [
        clause
        for clause in conversation.customer_clauses
        if _live_match(clause, COMPLAINT_FILING_RE) is not None and not clause.injected
    ]
    if not filings:
        return None
    filing = IntentCandidate("complaint", filings[-1], Strength.STRONG)
    if filing.clause.position < chosen.clause.position:
        return None
    # Later clauses of the filing's own message narrate the complaint unless they schedule something.
    if any(
        c.intent != "complaint"
        and not c.derived
        and _at(c) > _at(filing)
        and _is_explicit_request(conversation, c.clause)
        and (
            c.clause.message_id != filing.clause.message_id
            or _live_match(c.clause, BOOKING_ACT_RE) is not None
        )
        for c in candidates
    ):
        return None
    return filing


def _subject_at(conversation: Conversation, clause: Clause) -> set[str]:
    """The car a clause is about: every car named in its message so far, else in the latest
    earlier customer message naming one. A model and its plate in one message are one subject."""
    seen: dict[str, set[str]] = {}
    for earlier in conversation.customer_clauses:
        if (earlier.position, earlier.index) > (clause.position, clause.index):
            break
        seen.setdefault(earlier.message_id, set()).update(vehicle_mentions(earlier.text))
    for cars in reversed(seen.values()):
        if cars:
            return cars
    return set()


def _drop_retracted_pickup(
    conversation: Conversation, candidates: list[IntentCandidate]
) -> list[IntentCandidate]:
    """Choosing to drive in supersedes an earlier pickup enquiry: the schema calls that a booking."""
    retracted = [
        (clause.position, clause.index)
        for clause in conversation.customer_clauses
        if _live_match(clause, SELF_DROP_RE, denied_counts=True) is not None
    ]
    if not retracted:
        return candidates
    latest = max(retracted)
    return [
        candidate
        for candidate in candidates
        if candidate.intent != "pickup_drop" or (candidate.clause.position, candidate.clause.index) > latest
    ]


def explicit_booking_in_complaint(conversation: Conversation, slot: SlotState) -> bool:
    """Escalation and an independently requested appointment can both be recorded."""
    if not slot.authorised:
        return False
    if slot.consent is ConsentState.CUSTOMER_ACCEPTED:
        return True
    sources = {source.clause.message_id for source in (slot.date_source, slot.window_source) if source}
    if slot.consent_source:
        sources.add(slot.consent_source.message_id)
    return any(
        clause.message_id in sources and _live_match(clause, EXPLICIT_BOOKING_RE) is not None
        for clause in conversation.customer_clauses
    )


def _drop_withdrawn_cancellation(
    conversation: Conversation, candidates: list[IntentCandidate]
) -> list[IntentCandidate]:
    """ "Cancel mat karo" withdraws the cancellation asked for earlier in the thread."""
    withdrawals = [
        (clause.position, clause.index)
        for clause in conversation.customer_clauses
        for match in [CANCEL_MARKER_RE.search(clause.text)]
        if match is not None and clause.negated(match.start(), match.end())
    ]
    if not withdrawals:
        return candidates
    latest = max(withdrawals)
    return [
        candidate
        for candidate in candidates
        if candidate.intent != "cancel" or (candidate.clause.position, candidate.clause.index) > latest
    ]


def resolve_issue_category(conversation: Conversation, intent: str, *, scheduled: bool = True) -> str:
    """The fault the customer most recently described, with the schema's non-fault defaults."""
    fault = _latest_fault(conversation)
    text = conversation.customer_text(include_negated=False)
    everything = conversation.customer_text()
    if intent in ("service_booking", "pickup_drop"):
        if fault:
            return fault
        # The only thing the workshop does with a car it is handed is service it, so a booked
        # collection or self-drop with no fault named is a plain periodic service.
        handover = PICKUP_RE.search(text) or SELF_DROP_RE.search(text)
        implied = scheduled and bool(handover)
        return "periodic_service" if (PERIODIC_RE.search(text) or implied) else "other"
    if intent == "complaint":
        if fault:
            return fault
        billing_only = (
            BILLING_RE.search(everything) or THEFT_RE.search(everything) or REFUSAL_RE.search(everything)
        )
        return "none" if billing_only else "other"
    if intent in ("reschedule", "cancel"):
        return fault or "none"
    if intent == "other" and not any(RESOLVED_RE.search(c.text) for c in conversation.customer_clauses):
        return fault or "none"
    return "none"


def _latest_fault(conversation: Conversation) -> str | None:
    """The newest fault the customer named.

    A negated verb is part of the fault ("AC thanda nahi kar raha") and a past-tense repair is
    still what the complaint is about, so neither disqualifies a mention. A product named while
    asking to buy something is a sales interest, not a fault.
    """
    best: tuple[int, int, int, str] | None = None
    readable = [
        clause
        for clause in conversation.clauses
        if not clause.injected and (clause.operative or clause.authority is Authority.FORWARDED)
    ]
    for clause in readable:
        if _is_sales_clause(clause) or not _about_vehicle(clause):
            continue
        if RESOLVED_RE.search(clause.text):
            continue  # "AC ab theek hai" names the part but reports no live fault
        for name, pattern in FAULT_PATTERNS:
            match = _live_match(clause, pattern, denied_counts=True, tense_matters=False)
            if match is None:
                continue
            key = (clause.position, clause.index, -match.start(), name)
            if best is None or key > best:
                best = key
    return best[3] if best else None


def _about_vehicle(clause: Clause) -> bool:
    """False when the clause is plainly about something else the customer owns."""
    if not NON_VEHICLE_SUBJECT_RE.search(clause.text):
        return True
    return bool(VEHICLE_SUBJECT_RE.search(clause.text))


def _is_sales_clause(clause: Clause) -> bool:
    if FAULT_CONTEXT_RE.search(clause.text):
        return False
    if any(pattern.search(clause.text) for _, pattern in STRONG_INTEREST):
        return True
    return bool(ACQUIRE_RE.search(clause.text)) and any(
        pattern.search(clause.text) for _, pattern in WEAK_INTEREST
    )


def resolve_deadline(conversation: Conversation) -> Date | None:
    """The earliest date the customer says they need something by, read turn by turn.

    "Insurance kal khatm ho raha hai, jaldi renew kar dijiye" puts the date in one clause and the
    pressure in the next, so the whole turn is the unit.
    """
    latest: Date | None = None
    for message in conversation.customer_messages:
        clauses = [c for c in conversation.customer_clauses if c.message_id == message.id]
        if not clauses:
            continue
        if not any(DEMAND_RE.search(c.text) for c in clauses):
            continue
        if any(NO_HURRY_RE.search(c.text) for c in clauses):
            continue
        if all(SELF_PROMISE_RE.search(c.text) for c in clauses if DEMAND_RE.search(c.text)):
            continue
        spans = conversation.spans[message.id]
        for clause in clauses:
            if not clause.factual:
                continue
            allow_bare = bare_numbers_allowed(clause.text)
            for hit in date_hits(clause, spans, conversation.today, allow_bare=allow_bare):
                if hit.negated or hit.historical or hit.value < conversation.today:
                    continue
                latest = hit.value if latest is None else min(latest, hit.value)
    return latest


def resolve_urgency(conversation: Conversation, escalation: Escalation, deadline: Date | None) -> str:
    """high today/tomorrow or escalated, medium 2-9 days or this week, low beyond that."""
    if escalation.escalate:
        return "high"
    if deadline is not None:
        gap = (deadline - thread_today(conversation.now)).days
        if gap <= 1:
            return "high"
        return "medium" if gap <= URGENCY_MEDIUM_MAX_DAYS else "low"
    if THIS_WEEK_RE.search(conversation.customer_text(include_negated=False)):
        return "medium"
    return "low"


@dataclass(frozen=True)
class LeadDecision:
    lead: SalesLead
    evidence: tuple[Evidence, ...]
    uncertainty: frozenset[str]


def resolve_sales_lead(conversation: Conversation) -> LeadDecision:
    """A lead needs the customer's own live purchase interest, not a product word."""
    hits: list[tuple[Clause, str, Strength]] = []
    for clause in conversation.customer_clauses:
        if (
            not clause.factual
            or clause.clause_past
            or THIRD_PARTY_RE.search(clause.text)
            or DEALER_PITCH_RE.search(clause.text)
            or SALES_HISTORY_RE.search(clause.text)
            or SALES_NON_PURCHASE_RE.search(clause.text)
        ):
            continue
        rejected = SALES_WITHDRAWAL_RE.search(clause.text)
        products = {
            interest: (pattern, strength)
            for strength, patterns in ((Strength.STRONG, STRONG_INTEREST), (Strength.WEAK, WEAK_INTEREST))
            for interest, pattern in patterns
        }
        for interest, (pattern, strength) in products.items():
            match = pattern.search(clause.text)
            if not match:
                continue
            if rejected or clause.negated(match.start(), match.end()):
                hits = [hit for hit in hits if hit[1] != interest]
                continue
            if FAULT_CONTEXT_RE.search(clause.text):
                continue
            own_enquiry = _live_match(clause, ACQUIRE_RE) is not None
            # A demonstrable sales question can be split around a natural clause boundary.
            if not own_enquiry:
                own_enquiry = any(
                    other.factual
                    and not other.clause_past
                    and not other.clause_negated
                    and other.position == clause.position
                    and abs(other.index - clause.index) == 1
                    and conversation._enclosing_sentence(other.message_id, other.start, other.end)
                    == conversation._enclosing_sentence(clause.message_id, clause.start, clause.end)
                    and _live_match(other, ACQUIRE_RE) is not None
                    and not FAULT_CONTEXT_RE.search(other.text)
                    for other in conversation.customer_clauses
                )
            if not own_enquiry and strength is Strength.STRONG:
                own_enquiry = bool(IMPLICIT_SALES_ENQUIRY_RE.search(clause.text))
            if own_enquiry:
                hits.append((clause, interest, strength))
    if not hits:
        return LeadDecision(SalesLead(), (), frozenset())
    hits.sort(key=lambda hit: (hit[0].position, hit[0].index))
    clause, interest, _ = hits[-1]  # the latest substantive buying request is the primary lead
    quotes = tuple(
        conversation.evidence(
            "sales_lead",
            interest,
            found,
            reason="The customer shows interest sales can follow up.",
            widen=True,
        )
        for found, name, _ in hits
        if name == interest
    )
    uncertainty = (
        frozenset({"UNCERTAIN_SALES_INTEREST"}) if len({name for _, name, _ in hits}) > 1 else frozenset()
    )
    return LeadDecision(
        SalesLead(is_lead=True, interest=interest, evidence=[item.quote for item in quotes[:3]]),
        quotes[:3],
        uncertainty,
    )


def alternatives_without_choice(conversation: Conversation, slot: SlotState) -> bool:
    """Two live options and no selection: the thread cannot name one requested slot."""
    if slot.consent is ConsentState.CONFLICTED:
        return True
    return slot.live_options > 1 and not slot.consent.authorises and bool(_any(conversation, ALTERNATIVE_RE))
