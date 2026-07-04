import json

from mcp.server.fastmcp import FastMCP

# Create the Wellness MCP Server
mcp = FastMCP("WellnessMCPServer")


# 1. Food Nutrition Lookup Tool
@mcp.tool()
def lookup_food_nutrition(food_item: str) -> str:
    """Look up nutritional information (calories, protein, carbs, fat) for a food item.

    Args:
        food_item: The name of the food item to search for (e.g., chicken breast, oats, apple).
    """
    food_db = {
        "chicken breast": {
            "calories": 165,
            "protein": 31,
            "carbs": 0,
            "fat": 3.6,
            "unit": "100g",
        },
        "oats": {
            "calories": 389,
            "protein": 16.9,
            "carbs": 66.3,
            "fat": 6.9,
            "unit": "100g",
        },
        "apple": {
            "calories": 52,
            "protein": 0.3,
            "carbs": 13.8,
            "fat": 0.2,
            "unit": "100g",
        },
        "salmon": {
            "calories": 208,
            "protein": 20,
            "carbs": 0,
            "fat": 13,
            "unit": "100g",
        },
        "white rice": {
            "calories": 130,
            "protein": 2.7,
            "carbs": 28,
            "fat": 0.3,
            "unit": "100g",
        },
        "banana": {
            "calories": 89,
            "protein": 1.1,
            "carbs": 22.8,
            "fat": 0.3,
            "unit": "100g",
        },
        "egg": {
            "calories": 155,
            "protein": 13,
            "carbs": 1.1,
            "fat": 11,
            "unit": "100g",
        },
        "broccoli": {
            "calories": 34,
            "protein": 2.8,
            "carbs": 7,
            "fat": 0.4,
            "unit": "100g",
        },
        "almonds": {
            "calories": 579,
            "protein": 21,
            "carbs": 22,
            "fat": 49,
            "unit": "100g",
        },
        "greek yogurt": {
            "calories": 59,
            "protein": 10,
            "carbs": 3.6,
            "fat": 0.4,
            "unit": "100g",
        },
    }

    query = food_item.lower().strip()
    # Match substring
    for key, info in food_db.items():
        if key in query or query in key:
            return json.dumps({"food": key, "nutrition": info})

    # Generic estimation if not in database
    return json.dumps(
        {
            "food": food_item,
            "nutrition": {
                "calories": 150,
                "protein": 5,
                "carbs": 15,
                "fat": 5,
                "unit": "100g (estimated)",
            },
            "note": "Food not found in local database, showing generic estimation.",
        }
    )


# 2. Exercise Calories Burned Calculator Tool
@mcp.tool()
def calculate_exercise_calories(
    exercise_type: str, duration_minutes: int, weight_kg: float = 70.0
) -> str:
    """Calculate the estimated calories burned for a specific workout.

    Args:
        exercise_type: The type of exercise (e.g., running, walking, cycling, weightlifting, yoga).
        duration_minutes: The duration of the workout in minutes.
        weight_kg: The user's weight in kilograms (default is 70.0 kg).
    """
    # MET values (Metabolic Equivalent of Task)
    met_values = {
        "running": 9.8,
        "walking": 3.8,
        "cycling": 7.5,
        "weightlifting": 3.5,
        "yoga": 2.5,
        "swimming": 8.0,
        "hiit": 8.0,
        "jogging": 7.0,
    }

    met = 4.0  # default MET
    query = exercise_type.lower().strip()
    for key, value in met_values.items():
        if key in query or query in key:
            met = value
            break

    # Calories burned formula: MET * 3.5 * weight_kg / 200 * duration_minutes
    calories = met * 3.5 * weight_kg / 200.0 * duration_minutes
    return json.dumps(
        {
            "exercise": exercise_type,
            "duration_minutes": duration_minutes,
            "weight_kg": weight_kg,
            "estimated_calories_burned": round(calories),
            "met": met,
        }
    )


# 3. Daily Hydration Target Tool
@mcp.tool()
def calculate_hydration_target(weight_kg: float, activity_level: str) -> str:
    """Calculate the daily target water intake in milliliters.

    Args:
        weight_kg: The user's weight in kilograms.
        activity_level: The activity level (e.g., sedentary, active, athletic).
    """
    # Base hydration: 35ml per kg of body weight
    base_ml = weight_kg * 35.0

    # Extra hydration based on activity level
    activity_bonus = {"sedentary": 0.0, "active": 500.0, "athletic": 1000.0}

    level = activity_level.lower().strip()
    bonus = activity_bonus.get(level, 300.0)

    total_ml = base_ml + bonus
    return json.dumps(
        {
            "weight_kg": weight_kg,
            "activity_level": activity_level,
            "daily_hydration_target_ml": round(total_ml),
            "daily_hydration_target_liters": round(total_ml / 1000.0, 2),
        }
    )


if __name__ == "__main__":
    mcp.run()
