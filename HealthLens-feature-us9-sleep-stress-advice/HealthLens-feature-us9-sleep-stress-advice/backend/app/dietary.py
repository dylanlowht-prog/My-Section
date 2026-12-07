"""Transparent general meal ideas, not a clinical diet or an AI-generated nutrition plan."""
import re
from datetime import timedelta

CATALOG_VERSION = "meal-templates-v1"
SOURCES = [
    {"title":"HealthHub: Plan Your Meals with My Healthy Plate", "url":"https://www.healthhub.sg/well-being-and-lifestyle/food-diet-and-nutrition/plan-your-meals-with-my-healthy-plate"},
    {"title":"Food Standards Scotland: Cooking for people with allergies", "url":"https://www.foodstandards.gov.scot/consumer-advice/food-safety/food-allergies/cooking-for-people-with-allergies"},
]
GUIDELINES = [
    "Use the My Healthy Plate proportions as a general guide: half fruit and vegetables, one quarter wholegrains and one quarter protein foods.",
    "Check the ingredient labels of the products you buy. Brand ingredients and preparation methods can differ from these templates.",
    "Avoid cross-contact when preparing food for someone with allergies. A template match is not an allergen-free certification.",
]

def meal(id, slot, title, ingredients, allergens=(), vegan=True):
    return {"id":id,"slot":slot,"title":title,"ingredients":ingredients,"allergens":list(allergens),
        "vegan":vegan,"vegetarian":True,
        "preparation":"Prepare the grain and protein using their package directions. Wash and prepare produce; combine and serve. Check every packaged ingredient for your restrictions.",
        "portion_note":"General meal idea for one adult; adjust portions with appropriate professional guidance. No calorie or clinical targets are prescribed."}

# Explicit ingredients and declared ingredient allergens, with no sauces/blends hidden in recipes.
CATALOG = [
    meal("b1","breakfast","Oats with banana and pumpkin seeds",["rolled oats","banana","pumpkin seeds","water"],["oats","gluten"]),
    meal("b2","breakfast","Brown rice, chickpeas and fruit",["brown rice","chickpeas","tomato","orange"]),
    meal("b3","breakfast","Tofu wholemeal toast and fruit",["wholemeal bread","plain tofu","tomato","apple"],["wheat","gluten","soy"]),
    meal("b4","breakfast","Yoghurt oats with berries",["plain yoghurt","rolled oats","berries","pumpkin seeds"],["milk","oats","gluten"],False),
    meal("b5","breakfast","Egg toast with cucumber and orange",["eggs","wholemeal bread","cucumber","orange"],["egg","wheat","gluten"],False),
    meal("l1","lunch","Chickpea brown rice bowl",["chickpeas","brown rice","broccoli","carrot","olive oil","apple"]),
    meal("l2","lunch","Tofu rice with leafy vegetables",["plain tofu","brown rice","spinach","carrot","olive oil","pear"],["soy"]),
    meal("l3","lunch","Lentil quinoa salad",["lentils","quinoa","cucumber","tomato","olive oil","orange"]),
    meal("l4","lunch","Egg and vegetable wholemeal wrap",["eggs","wholemeal wrap","lettuce","tomato","apple"],["egg","wheat","gluten"],False),
    meal("l5","lunch","Peanut chickpea quinoa bowl",["peanuts","chickpeas","quinoa","cucumber","tomato","orange"],["peanut"]),
    meal("d1","dinner","Lentils, brown rice and vegetables",["lentils","brown rice","broccoli","carrot","olive oil","pear"]),
    meal("d2","dinner","Tofu quinoa vegetable plate",["plain tofu","quinoa","spinach","tomato","olive oil","orange"],["soy"]),
    meal("d3","dinner","Chickpea wholemeal pasta",["chickpeas","wholemeal pasta","tomato","spinach","olive oil","apple"],["wheat","gluten"]),
    meal("d4","dinner","Egg and brown rice vegetable bowl",["eggs","brown rice","broccoli","carrot","olive oil","orange"],["egg"],False),
    meal("d5","dinner","Chickpea quinoa vegetable plate",["chickpeas","quinoa","broccoli","tomato","olive oil","pear"]),
]

ALLERGY_ALIASES = {
    "peanut":"peanut","peanuts":"peanut", "nut":"tree_nut","nuts":"tree_nut", "tree nut":"tree_nut","tree nuts":"tree_nut",
    "almond":"tree_nut","almonds":"tree_nut","cashew":"tree_nut","cashews":"tree_nut","walnut":"tree_nut","walnuts":"tree_nut",
    "milk":"milk","dairy":"milk","lactose":"milk", "egg":"egg","eggs":"egg", "soy":"soy","soya":"soy",
    "wheat":"wheat","gluten":"gluten","oats":"oats","oat":"oats", "sesame":"sesame",
    "fish":"fish","shellfish":"shellfish","prawn":"shellfish","prawns":"shellfish","shrimp":"shellfish","crab":"shellfish",
    "celery":"celery","mustard":"mustard","lupin":"lupin","molluscs":"mollusc","sulphites":"sulphite","sulfites":"sulphite",
}
NONE = {"none", "no allergies", "no known allergies", "no food allergies", "nil", "n/a"}
DIETS = {"none":"standard","no restriction":"standard","no restrictions":"standard","no dietary restrictions":"standard", "standard":"standard","balanced":"standard","omnivore":"standard",
    "vegetarian":"vegetarian","vegan":"vegan","dairy free":"dairy_free","dairy-free":"dairy_free","gluten free":"gluten_free","gluten-free":"gluten_free"}


def parse_allergies(value):
    text = str(value or "").strip().lower()
    if text in NONE: return set(), None
    if not text: return set(), "Please provide your food allergies, or explicitly enter None if you have none."
    # Only explicit lists are accepted. Negations, uncertain descriptions and
    # unrecognized foods are never silently interpreted as safe.
    tokens = [v.strip() for v in re.split(r",|;|/|\band\b",text) if v.strip()]
    if not tokens or any(token not in ALLERGY_ALIASES for token in tokens):
        return set(), "Your allergy entry could not be fully interpreted. Update it to an explicit allergy list before using meal suggestions."
    selected = {ALLERGY_ALIASES[token] for token in tokens}
    if "tree_nut" in selected: selected.add("peanut")  # Conservative handling of broad nut entries.
    return selected, None


def build_plan(profile, week):
    allergens, allergy_error = parse_allergies(profile.get("allergies"))
    raw_diet = str(profile.get("diet") or "").strip().lower()
    diet = DIETS.get(raw_diet)
    warnings = []
    if allergy_error: warnings.append(allergy_error)
    if diet is None:
        warnings.append("Your dietary preference is missing or unsupported. This prototype supports standard, vegetarian, vegan, dairy-free and gluten-free; use professional guidance for other restrictions.")
    missing = [field for field in ("age","height_cm","weight_kg","goals") if not profile.get(field)]
    mode = "baseline" if missing else "profile_matched"
    if missing: warnings.append("Some profile metrics are missing. Baseline general guidance is shown; update your profile for future personalization.")
    blocked = bool(allergy_error or diet is None)
    allowed = []
    if not blocked:
        excluded = set(allergens)
        if diet == "dairy_free": excluded.add("milk")
        if diet == "gluten_free": excluded.update({"gluten","wheat","oats"})
        allowed = [item for item in CATALOG if not set(item["allergens"]) & excluded and (diet != "vegan" or item["vegan"])]
    slots = {slot:[item for item in allowed if item["slot"]==slot] for slot in ("breakfast","lunch","dinner")}
    days = []
    if not blocked and all(slots.values()):
        for index in range(7):
            meals=[]
            for slot, items in slots.items():
                item=dict(items[(index+week.toordinal()) % len(items)])
                item["reason"] = "Selected from curated general meal templates using your stated dietary preference and recognized allergy exclusions. Not a clinical or calorie-targeted plan."
                meals.append(item)
            days.append({"date":(week+timedelta(days=index)).isoformat(),"meals":meals})
    elif not blocked:
        blocked=True
        warnings.append("No complete meal schedule matches the supported restrictions. Review your profile with appropriate guidance.")
    return {"week_start":week.isoformat(),"week_end":(week+timedelta(days=6)).isoformat(),"days":days,
        "mode": "guidance_only" if blocked else mode, "generation_method":"Curated templates with deterministic profile filters; no AI model or dietitian review",
        "matched_diet":diet,"excluded_allergens":sorted(allergens),"warnings":warnings,"missing_metrics":missing,
        "guidelines":GUIDELINES,"sources":SOURCES,"catalog_version":CATALOG_VERSION,
        "notice":"General meal ideas only. Check actual product ingredients and cross-contact risks. This does not diagnose conditions, prescribe a diet or guarantee allergy safety."}


def filter_plan(plan, query):
    query=query.strip().casefold()
    days=[]
    for day in plan["days"]:
        matches=[item for item in day["meals"] if not query or query in " ".join([item["title"],item["slot"],*item["ingredients"]]).casefold()]
        days.append({**day,"meals":matches})
    # Shopping list contains unique ingredient names only, no invented quantities.
    ingredients=sorted({ingredient for day in days for item in day["meals"] for ingredient in item["ingredients"]})
    return {**plan,"days":days,"query":query,"match_count":sum(len(day["meals"]) for day in days),"shopping_list":ingredients}
