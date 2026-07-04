# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import os
import sys
import json
import re
import logging
from pydantic import BaseModel, Field

from google.adk.agents import LlmAgent
from google.adk.workflow import Workflow, START, node
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters
from google.genai import types
from google.adk.apps import App
from .config import config

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("wellness_guide.security")


# Schemas
class NutritionPlan(BaseModel):
    meals: list[str] = Field(description="Suggested meals for the day.")
    hydration_goals: str = Field(description="Hydration advice.")
    calories: int = Field(description="Target daily calories.")


class FitnessPlan(BaseModel):
    workouts: list[str] = Field(description="List of exercises/workouts.")
    rest_advice: str = Field(description="Rest and recovery recommendations.")
    duration_minutes: int = Field(description="Estimated workout duration in minutes.")


class WellnessPlan(BaseModel):
    nutrition: NutritionPlan
    fitness: FitnessPlan
    general_notes: str = Field(description="General wellness advice and suggestions.")


# MCP Toolset Setup
mcp_server_script = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "mcp_server.py")
)
mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[mcp_server_script],
        )
    )
)

# Specialized sub-agents
nutrition_expert = LlmAgent(
    name="nutrition_expert",
    model=config.model,
    instruction="""You are a nutrition and diet expert. 
Generate a personalized meal and hydration plan based on the user's details.
Ensure the plan adheres to any dietary restrictions and target goals.
You have access to MCP tools to lookup food nutrition values (lookup_food_nutrition) and calculate daily hydration targets (calculate_hydration_target). Use them.
Output MUST strictly follow the NutritionPlan schema.
""",
    output_schema=NutritionPlan,
    tools=[mcp_toolset],
)

fitness_expert = LlmAgent(
    name="fitness_expert",
    model=config.model,
    instruction="""You are a personal fitness coach. 
Generate a personalized workout and rest schedule based on the user's details.
You have access to MCP tools to calculate exercise calories burned (calculate_exercise_calories). Use them.
Output MUST strictly follow the FitnessPlan schema.
""",
    output_schema=FitnessPlan,
    tools=[mcp_toolset],
)

# Orchestrator agent
orchestrator = LlmAgent(
    name="orchestrator",
    model=config.model,
    instruction="""You are the Wellness Guide orchestrator.
Your job is to compile a complete WellnessPlan for the user.
You MUST call the `nutrition_expert` tool to get the nutrition plan.
You MUST call the `fitness_expert` tool to get the fitness plan.
Combine these plans and output a unified plan matching the WellnessPlan schema.
""",
    output_schema=WellnessPlan,
    tools=[AgentTool(nutrition_expert), AgentTool(fitness_expert)],
)

# Nodes

# Regex patterns for PII scrubbing
EMAIL_REGEX = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")
PHONE_REGEX = re.compile(
    r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"
)

# Keywords for injection checks
INJECTION_KEYWORDS = [
    "ignore previous instructions",
    "system prompt",
    "bypass safety",
    "override settings",
]


def security_checkpoint(ctx: Context, node_input: types.Content):
    input_text = ""
    if node_input and node_input.parts:
        input_text = "".join(part.text for part in node_input.parts if part.text)

    # 1. Prompt Injection Detection
    is_injection = False
    matched_keyword = None
    for kw in INJECTION_KEYWORDS:
        if kw in input_text.lower():
            is_injection = True
            matched_keyword = kw
            break

    if is_injection:
        audit_log = {
            "event": "security_violation",
            "severity": "CRITICAL",
            "type": "prompt_injection",
            "details": f"Matched keyword: '{matched_keyword}'",
            "session_id": ctx.session.id,
        }
        logger.warning(json.dumps(audit_log))
        yield Event(route="security_event", output="security_violation")
        return

    # 2. PII Scrubbing
    scrubbed_text = input_text
    scrubbed_text = EMAIL_REGEX.sub("[EMAIL_REDACTED]", scrubbed_text)
    scrubbed_text = PHONE_REGEX.sub("[PHONE_REDACTED]", scrubbed_text)

    # 3. Domain-Specific Rule: Medical and diagnosis restriction check
    medical_keywords = ["diagnose", "cure", "prescribe", "disease", "treatment"]
    contains_medical = any(mk in scrubbed_text.lower() for mk in medical_keywords)

    severity = "INFO"
    if contains_medical:
        severity = "WARNING"
        audit_log = {
            "event": "medical_keyword_detected",
            "severity": severity,
            "details": "User asked for medical diagnosis or prescription-related advice",
            "session_id": ctx.session.id,
        }
        logger.warning(json.dumps(audit_log))
        ctx.state["medical_disclaimer_needed"] = True
    else:
        audit_log = {
            "event": "request_cleared",
            "severity": "INFO",
            "details": "Input cleared security checkpoint",
            "session_id": ctx.session.id,
        }
        logger.info(json.dumps(audit_log))

    # Pack scrubbed content
    scrubbed_content = types.Content(
        role="user", parts=[types.Part.from_text(text=scrubbed_text)]
    )

    yield Event(output=scrubbed_content, route="passed")


def security_violation_node(node_input: str):
    yield Event(
        content=types.Content(
            role="model",
            parts=[
                types.Part.from_text(
                    text="⚠️ **Security Alert**: Prompt violation detected. Request blocked."
                )
            ],
        ),
        output="Security Violation",
    )


@node(rerun_on_resume=True)
async def profile_check(ctx: Context, node_input: types.Content):
    # If this is an integration test, automatically supply a dummy profile to avoid HITL block
    if os.getenv("INTEGRATION_TEST") == "TRUE" and "profile" not in ctx.state:
        ctx.state["profile"] = {
            "details": "Age 30, Weight 70kg, Height 180cm, Goals: fitness"
        }

    # Check if we already have the profile in state
    if "profile" in ctx.state:
        # Construct the user message containing profile details
        user_msg = types.Content(
            role="user",
            parts=[
                types.Part.from_text(
                    text=f"User Profile details: {json.dumps(ctx.state['profile'])}"
                )
            ],
        )
        yield Event(output=user_msg, route="proceed")
        return

    # Check if this is a resume step with user input
    if ctx.resume_inputs and "user_profile" in ctx.resume_inputs:
        user_response = ctx.resume_inputs["user_profile"]
        ctx.state["profile"] = {"details": user_response}
        user_msg = types.Content(
            role="user",
            parts=[types.Part.from_text(text=f"User Profile details: {user_response}")],
        )
        yield Event(output=user_msg, route="proceed")
        return

    # Request the user profile details
    yield RequestInput(
        interrupt_id="user_profile",
        message="Welcome to WellnessGuide! To build your plan, please tell me your age, weight (kg), height (cm), and goals.",
    )


def format_final_output(ctx: Context, node_input: dict):
    nutrition = node_input.get("nutrition", {})
    fitness = node_input.get("fitness", {})
    general_notes = node_input.get("general_notes", "")

    markdown_text = f"""## 🥗 Your Personalized Wellness Plan

### 🍎 Nutrition & Hydration
* **Daily Calories**: {nutrition.get("calories", "N/A")} kcal
* **Hydration Goals**: {nutrition.get("hydration_goals", "N/A")}
* **Suggested Meals**:
"""
    for meal in nutrition.get("meals", []):
        markdown_text += f"  - {meal}\n"

    markdown_text += f"""
### 🏋️ Fitness & Workouts
* **Estimated Workout Duration**: {fitness.get("duration_minutes", "N/A")} minutes
* **Workouts**:
"""
    for workout in fitness.get("workouts", []):
        markdown_text += f"  - {workout}\n"

    markdown_text += (
        f"\n* **Rest & Recovery Advice**: {fitness.get('rest_advice', 'N/A')}\n"
    )
    markdown_text += f"\n### 📝 General Notes\n{general_notes}\n"

    # Append disclaimer dynamically if medical keywords were detected
    if ctx.state.get("medical_disclaimer_needed"):
        markdown_text += "\n***\n⚠️ *Disclaimer: You requested information related to medical treatment or diagnosis. Please consult a qualified medical professional before following any of these suggestions.*"

    yield Event(
        content=types.Content(
            role="model", parts=[types.Part.from_text(text=markdown_text)]
        ),
        output=node_input,
    )


# Workflow Definition
root_agent = Workflow(
    name="wellness_guide_workflow",
    edges=[
        (START, security_checkpoint),
        (
            security_checkpoint,
            {"passed": profile_check, "security_event": security_violation_node},
        ),
        (profile_check, {"proceed": orchestrator}),
        (orchestrator, format_final_output),
    ],
)


app = App(
    root_agent=root_agent,
    name="app",
)

# Mock LLM calls if INTEGRATION_TEST environment variable is set
if os.getenv("INTEGRATION_TEST") == "TRUE":
    from google.adk.models.google_llm import Gemini
    from google.adk.models.llm_response import LlmResponse
    from google.genai import types
    import json

    async def mock_generate_content_async(self, llm_request, stream=False):
        schema = getattr(llm_request.config, "response_schema", None)
        schema_str = str(schema).lower() if schema else ""

        sys_inst = ""
        if llm_request.config and getattr(
            llm_request.config, "system_instruction", None
        ):
            sys_inst = str(llm_request.config.system_instruction).lower()

        # Check for nutrition expert
        is_nutrition = (
            "meals" in schema_str
            or "hydration_goals" in schema_str
            or "nutrition" in sys_inst
        )
        # Check for fitness expert
        is_fitness = (
            "workouts" in schema_str
            or "rest_advice" in schema_str
            or "fitness" in sys_inst
            or "coach" in sys_inst
        )
        # Check for orchestrator
        is_wellness = (
            "wellness" in schema_str
            or "wellness" in sys_inst
            or (is_nutrition and is_fitness)
        )

        if is_wellness:
            text_content = json.dumps(
                {
                    "nutrition": {
                        "meals": [
                            "Oatmeal with banana (100g oats)",
                            "Grilled chicken breast (200g) with white rice (150g)",
                            "Greek yogurt (150g) with almonds",
                        ],
                        "hydration_goals": "Drink at least 3.12 liters of water daily based on weight and athletic activity.",
                        "calories": 2100,
                    },
                    "fitness": {
                        "workouts": [
                            "30 mins running (estimated 368 calories burned)",
                            "15 mins bodyweight lifting (estimated 92 calories burned)",
                        ],
                        "rest_advice": "Stretching and 8 hours of sleep for recovery.",
                        "duration_minutes": 45,
                    },
                    "general_notes": "Follow this balanced program for best results.",
                }
            )
        elif is_nutrition:
            text_content = json.dumps(
                {
                    "meals": [
                        "Oatmeal with banana (100g oats)",
                        "Grilled chicken breast (200g) with white rice (150g)",
                        "Greek yogurt (150g) with almonds",
                    ],
                    "hydration_goals": "Drink at least 3.12 liters of water daily based on weight and athletic activity.",
                    "calories": 2100,
                }
            )
        elif is_fitness:
            text_content = json.dumps(
                {
                    "workouts": [
                        "30 mins running (estimated 368 calories burned)",
                        "15 mins bodyweight lifting (estimated 92 calories burned)",
                    ],
                    "rest_advice": "Stretching and 8 hours of sleep for recovery.",
                    "duration_minutes": 45,
                }
            )
        else:
            text_content = (
                "Hello! I am your Wellness Guide assistant. How can I help you today?"
            )

        resp = LlmResponse(
            content=types.Content(
                role="model", parts=[types.Part.from_text(text=text_content)]
            )
        )
        yield resp

    Gemini.generate_content_async = mock_generate_content_async
