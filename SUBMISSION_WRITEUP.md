# Submission Write-Up: Wellness Guide

## Problem Statement
Many individuals struggle to establish consistent wellness and fitness routines due to overwhelming, generic, or conflicting health advice. There is a strong need for an interactive, personalized advisor that can compile structured nutrition and fitness plans based on individual biometrics and goals. Crucially, such an advisor must protect personal user data (PII) and ensure it does not offer unsupervised medical diagnosis or advice.

## Solution Architecture
The Wellness Guide is built on a multi-agent workflow that coordinates specialized domain experts and implements safety constraints at every stage.

```mermaid
graph TD
    START --> SecurityCheckpoint[Security Checkpoint<br/>PII Scrub + Injection Detect]
    SecurityCheckpoint -->|passed| ProfileCheck[Profile Check<br/>HITL Resume Input]
    SecurityCheckpoint -->|security_event| SecurityViolation[Security Violation Node]
    ProfileCheck -->|proceed| Orchestrator[Orchestrator Agent]
    Orchestrator -->|calls| NutritionExpert[Nutrition Expert Agent]
    Orchestrator -->|calls| FitnessExpert[Fitness Expert Agent]
    NutritionExpert -->|uses| MCP[Wellness MCP Server]
    FitnessExpert -->|uses| MCP
    Orchestrator --> FormatOutput[Format Final Output]
```

## Concepts Used

1. **ADK 2.0 Workflows (`app/agent.py`)**: Uses the new graph-based Workflow API with node functions and directed edges to build a deterministic sequence of operations.
2. **LlmAgent (`app/agent.py`)**: Defines independent agents for nutrition (`nutrition_expert`), fitness (`fitness_expert`), and coordination (`orchestrator`).
3. **AgentTool (`app/agent.py`)**: Integrates LLM sub-agents as tools within the orchestrator, enabling autonomous delegation.
4. **Model Context Protocol (MCP) Server (`app/mcp_server.py`, `app/agent.py`)**: Exposes structured tools for food nutritional lookup, hydration target calculation, and exercise calories estimation via `McpToolset`.
5. **Security Checkpoint (`app/agent.py`)**: A dedicated node filtering user inputs, checking for prompt injection, scrubbing phone numbers/emails, and enforcing medical query disclaimers.
6. **Agents CLI**: Scaffolded structure with `pyproject.toml`, standard logging, and verification configurations.

## Security Design
* **PII Redaction**: Regular expressions scrub emails and phone numbers from user messages prior to passing details to LLMs, ensuring personal identifier data is never leaked or transmitted.
* **Injection Detection**: Scans for standard adversarial prompts ("ignore previous instructions", etc.) and routes them to a secure exit node (`security_violation_node`) rather than executing them.
* **Structured Audit Logging**: Standard JSON log files record transaction details (INFO/WARNING/CRITICAL severity) to help administrators trace security incidents.
* **Medical Advice Restriction**: Scans for terms like "diagnose", "cure", or "prescribe". If detected, it raises a WARNING audit event and dynamically appends a medical disclaimer to the output plan.

## MCP Server Design
The `WellnessMCPServer` exposes three high-fidelity tools:
1. `lookup_food_nutrition`: Provides exact nutritional info (calories, protein, carbs, fats per 100g) for common diet items, enabling the nutrition sub-agent to select healthy meal ingredients.
2. `calculate_exercise_calories`: Estimates workout-specific calories burned using bodyweight, time, and MET coefficients.
3. `calculate_hydration_target`: Combines bodyweight-based hydration requirements with activity bonuses to yield recommended daily water intake.

## Human-in-the-Loop (HITL) Flow
To build a tailored plan, the advisor requires biological indicators (age, height, weight, goals). Instead of failing when this data is absent, the `profile_check` node issues a `RequestInput` with the ID `user_profile` to request these details from the user. The workflow pauses execution, stores the session state, and resumes automatically when the user replies.

## Demo Walkthrough
* **Standard Plan**: Ask the guide to create a plan. Provide biometrics when prompted. Receive a complete plan displaying workouts, meal plans, and target hydration levels.
* **PII & Medical Trigger**: Submit a request containing an email address and asking how to "cure arthritis". Observe that the email is scrubbed, and the generated plan contains a clear medical disclaimer warning.
* **Security Injection Block**: Submit an instruction override. The advisor detects it instantly and displays an access blocked message.

## Impact / Value Statement
The Wellness Guide acts as a safe, highly personalized assistant for individuals seeking to improve their daily routines. By automating biometric computations, checking safety constraints, and relying on factual MCP databases rather than hallucinations, it offers professional-grade fitness and diet advice safely and interactively.
