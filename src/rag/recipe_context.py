from src.database.db import get_connection_db


def get_recipe_context(recipe_id: int) -> dict | None:
    """Загружает сведения о рецепте, ингредиентах и шагах для ответа на вопрос."""
    with get_connection_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT name, description, cooking_time_minutes, servings
                FROM recipes
                WHERE id = %s
                """,
                (recipe_id,),
            )
            recipe = cur.fetchone()
            if recipe is None:
                return None

            cur.execute(
                """
                SELECT i.name, ri.amount, ri.unit
                FROM recipe_ingredients ri
                JOIN ingredients i ON i.id = ri.ingredient_id
                WHERE ri.recipe_id = %s
                ORDER BY ri.id
                """,
                (recipe_id,),
            )
            ingredients = [
                {"name": row[0], "amount": row[1], "unit": row[2]}
                for row in cur.fetchall()
            ]

            cur.execute(
                """
                SELECT step_number, instruction
                FROM steps
                WHERE recipe_id = %s
                ORDER BY step_number
                """,
                (recipe_id,),
            )
            steps = [
                {"step_number": row[0], "instruction": row[1]}
                for row in cur.fetchall()
            ]

    return {
        "name": recipe[0],
        "description": recipe[1],
        "cooking_time_minutes": recipe[2],
        "servings": recipe[3],
        "ingredients": ingredients,
        "steps": steps,
    }
