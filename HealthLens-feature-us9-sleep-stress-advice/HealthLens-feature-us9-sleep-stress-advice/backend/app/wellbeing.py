"""AI ranks bounded lifestyle tips; no unconstrained medical text is displayed."""
import json
import os
import httpx
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

VERSION = "wellbeing-tips-v1"
SLEEP_SOURCE = "https://www.nhs.uk/every-mind-matters/mental-health-issues/sleep/"
STRESS_SOURCE = "https://www.who.int/news-room/questions-and-answers/item/stress"
BREATH_SOURCE = "https://www.nhs.uk/mental-health/self-help/guides-tools-and-activities/breathing-exercises-for-stress/"
TIPS = {
    "sleep_routine": {"category":"sleep","title":"Keep a consistent sleep routine","action":"Aim for a regular bedtime and wake-up routine that fits your circumstances.","source":SLEEP_SOURCE},
    "sleep_winddown": {"category":"sleep","title":"Make room to wind down","action":"Choose a calming activity before bed and give yourself time to settle.","source":SLEEP_SOURCE},
    "sleep_screens": {"category":"sleep","title":"Review your bedtime screen habit","action":"Try putting your phone away as part of preparing for sleep.","source":SLEEP_SOURCE},
    "sleep_room": {"category":"sleep","title":"Review your sleeping environment","action":"Notice whether light, noise or comfort in your bedroom makes it harder to rest.","source":SLEEP_SOURCE},
    "stress_routine": {"category":"stress","title":"Keep a manageable daily routine","action":"Plan a simple routine with space for meals, rest and activities that matter to you.","source":STRESS_SOURCE},
    "stress_connect": {"category":"stress","title":"Stay connected to support","action":"Consider talking with someone you trust about what is feeling demanding.","source":STRESS_SOURCE},
    "stress_breathing": {"category":"stress","title":"Try gentle, comfortable breathing","action":"If comfortable, pause and breathe gently without forcing the breath. Stop if uncomfortable; use the linked NHS guide for fuller instructions.","source":BREATH_SOURCE},
    "stress_practice": {"category":"stress","title":"Practise a stress-management skill","action":"Explore a short exercise from WHO's stress-management resources and choose one you find manageable.","source":STRESS_SOURCE},
}
FAILURE = "Unable to generate recommendations. Please try again later."

class TipSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tip_ids: list[str] = Field(min_length=2,max_length=3)

    @model_validator(mode="after")
    def unique_ids(self):
        if len(set(self.tip_ids)) != len(self.tip_ids): raise ValueError("Duplicate tips")
        return self

async def choose_tips(category, context):
    allowed = {key:value for key,value in TIPS.items() if value["category"]==category}
    schema=TipSelection.model_json_schema()
    schema["properties"]["tip_ids"]["items"]={"type":"string","enum":list(allowed)}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(180.0,connect=5.0)) as client:
            result=await client.post(os.getenv("OLLAMA_URL","http://localhost:11434")+"/api/chat",json={
                "model":os.getenv("OLLAMA_MODEL","llama3.2:3b"),"stream":False,"format":schema,
                "messages":[{"role":"system","content":"Select and rank 2 or 3 of the supplied general lifestyle tip IDs for the selected category and structured context. Return only JSON with tip_ids. Do not invent tips, diagnoses, medications, explanations or health targets. These are lifestyle supports, not treatment."},
                    {"role":"user","content":json.dumps({"category":category,"context":context,"allowed_tips":allowed})}],
                "options":{"temperature":0.1,"num_predict":128,"num_ctx":2048}})
            result.raise_for_status()
            selected=TipSelection.model_validate_json(result.json()["message"]["content"])
            if not set(selected.tip_ids)<=set(allowed): raise ValueError("Unsupported tip")
            return selected.tip_ids
    except (httpx.HTTPError,ValueError,KeyError,TypeError):
        raise HTTPException(503,FAILURE)

def recommendations(ids,category,context):
    if category=="sleep":
        reason="You selected better sleep as a goal." if context.get("sleep_goal") else "You have recent recorded sleep data."
        if context.get("recent_sleep_average") is not None:
            reason+=f" Your available recent sleep logs average {context['recent_sleep_average']} hours; no diagnosis is inferred."
    else:
        reason="Stress management was selected using your available stress information."
        if context.get("stress_level") is not None: reason+=f" Your profile reports stress at {context['stress_level']}/10."
        if context.get("recent_stress_average") is not None: reason+=f" Recent recorded stress averages {context['recent_stress_average']}/10."
    return [{"id":id,**TIPS[id],"context_note":reason} for id in ids]
