from datasets import load_dataset
from scripts.load_data import parse_ingredients

ds = load_dataset("epishchik/RuRecipes-93k", split="train[:10]")

for i, recipe in enumerate(ds):
    print(f"\nРецепт {i + 1}: {recipe['title']}")
    print(f"Необработанные ингредиенты: {recipe['ingredients']}")

    parsed_ingredients = parse_ingredients(recipe['ingredients'])

    print("\nРаспарсенные ингредиенты: ")
    for ingredient in parsed_ingredients:
        print(f" - {ingredient['name']}: {ingredient['amount']} {ingredient['unit']}")
    print("\n")