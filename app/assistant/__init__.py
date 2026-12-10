"""« mosa3dik thaki » — agent conversationnel d'inclusion financière des barbechas.

Principe : l'IA comprend et rédige, le code calcule.

    config/   réglages YAML + secrets .env (SecretStr)
    engines/  couche LLM « Moteur » (Strategy) : en ligne (Gemini), local (Ollama), chaîne de repli   [étape 2]
    tools/    registre d'outils (nom, description, schéma JSON, fonction Python)                     [étape 3]
    agent/    consignes, mémoire, suggestions, confidentialité, audit                                [étape 4]
    health.py état de la base et des moteurs (GET /health)
"""
