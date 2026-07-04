import json
from unittest.mock import patch

import pytest
from google.adk.models.llm_response import LlmResponse
from google.genai import types


@pytest.fixture(autouse=True)
def mock_llm_calls():
    async def mock_generate_content_async(self, llm_request, stream):
        # Determine which schema or expert is being called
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

    with patch(
        "google.adk.models.google_llm.Gemini.generate_content_async",
        mock_generate_content_async,
    ):
        yield
