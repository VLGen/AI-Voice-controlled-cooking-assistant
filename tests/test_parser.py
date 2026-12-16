import pytest
from scripts.load_data import parse_ingredients


class TestParseSingleIngredient:
    @pytest.mark.parametrize(
        ("ingredient", "expected"),
        [
            ("Мука - 200 г", {"name": "Мука", "amount": "200", "unit": "г"}),
            ("Сахар - 100г", {"name": "Сахар", "amount": "100", "unit": "г"}),
            ("Молоко - 1.5 л", {"name": "Молоко", "amount": "1.5", "unit": "л"}),
            ("Сахар - 2,5 ст. л.", {"name": "Сахар", "amount": "2,5", "unit": "ст. л."}),
            ("Вода - 1/2 стакана", {"name": "Вода", "amount": "1/2", "unit": "стакана"}),
            ("Яйца - 2 шт.", {"name": "Яйца", "amount": "2", "unit": "шт."}),
            ("Сахар - 0 г", {"name": "Сахар", "amount": "0", "unit": "г"}),
            ("Соль - 5 г", {"name": "Соль", "amount": "5", "unit": "г"}),
        ],
    )
    def test_with_amount_and_unit(self, ingredient, expected):
        assert parse_ingredients([ingredient]) == [expected]

    @pytest.mark.parametrize(
        ("ingredient", "expected"),
        [
            ("Соль - по вкусу", {"name": "Соль", "amount": "", "unit": "по вкусу"}),
            ("Перец - щепотка", {"name": "Перец", "amount": "", "unit": "щепотка"}),
            ("Мука - ", {"name": "Мука", "amount": "", "unit": ""}),
        ],
    )
    def test_without_amount(self, ingredient, expected):
        assert parse_ingredients([ingredient]) == [expected]

    @pytest.mark.parametrize(
        ("ingredient", "expected"),
        [
            ("Соль", {"name": "Соль", "amount": "", "unit": ""}),
            ("Соль-перец", {"name": "Соль-перец", "amount": "", "unit": ""}),
            ("Сгущённое молоко", {"name": "Сгущённое молоко", "amount": "", "unit": ""}),
            ("Соль -", {"name": "Соль -", "amount": "", "unit": ""}),
        ],
    )
    def test_without_delimiter(self, ingredient, expected):
        assert parse_ingredients([ingredient]) == [expected]

    @pytest.mark.parametrize("ingredient", ["   ", ""])
    def test_empty_ingredients_are_omitted(self, ingredient):
        assert parse_ingredients([ingredient]) == []

    @pytest.mark.parametrize("ingredient", ["*", "для соуса:", "для подачи:"])
    def test_section_markers_are_omitted(self, ingredient):
        assert parse_ingredients([ingredient]) == []

    @pytest.mark.parametrize(
        ("ingredient", "expected"),
        [
            ("Курица - филе - 500 г", {"name": "Курица - филе", "amount": "500", "unit": "г"}),
            ("Мука 1 сорт - 200 г", {"name": "Мука 1 сорт", "amount": "200", "unit": "г"}),
            ("Мука - - по вкусу", {"name": "Мука", "amount": "", "unit": "по вкусу"}),
            ("Мука - 200 - 300 г", {"name": "Мука", "amount": "200 - 300", "unit": "г"}),
        ],
    )
    def test_name_containing_delimiter_or_digits(self, ingredient, expected):
        assert parse_ingredients([ingredient]) == [expected]

    def test_name_whitespace_is_preserved(self):
        assert parse_ingredients(["  Соль  -  5 г  "]) == [
            {"name": "Соль", "amount": "5", "unit": "г"}
        ]

    @pytest.mark.parametrize(
        ("ingredient", "expected"),
        [
            (" - 100 г", {"name": "", "amount": "100", "unit": "г"}),
            (" - по вкусу", {"name": "", "amount": "", "unit": "по вкусу"}),
            (" - ", {"name": "", "amount": "", "unit": ""}),
        ],
    )
    def test_empty_name(self, ingredient, expected):
        assert parse_ingredients([ingredient]) == [expected]

    @pytest.mark.parametrize(
        ("ingredient", "expected"),
        [
            ("Вода - 200 мл (200 г)", {"name": "Вода", "amount": "200", "unit": "мл"}),
            ("Вода - 2 1/2 стакана", {"name": "Вода", "amount": "2", "unit": "1/2 стакана"}),
            ("Яйца - 10-12 шт.", {"name": "Яйца", "amount": "10-12", "unit": "шт."}),
        ],
    )
    def test_only_first_number_is_used_as_amount(self, ingredient, expected):
        assert parse_ingredients([ingredient]) == [expected]


class TestParseIngredientsList:
    def test_empty_list_returns_empty_list(self):
        assert parse_ingredients([]) == []

    def test_multiple_ingredients_preserve_order(self):
        ingredients = [
            "Мука - 200 г",
            "Соль",
            "Вода - 1/2 стакана",
            "Перец - по вкусу",
        ]

        assert parse_ingredients(ingredients) == [
            {"name": "Мука", "amount": "200", "unit": "г"},
            {"name": "Соль", "amount": "", "unit": ""},
            {"name": "Вода", "amount": "1/2", "unit": "стакана"},
            {"name": "Перец", "amount": "", "unit": "по вкусу"},
        ]

    def test_empty_ingredients_are_omitted_from_lists(self):
        ingredients = ["Мука - 200 г", "Соль", "", "Перец - щепотка"]

        assert parse_ingredients(ingredients) == [
            {"name": "Мука", "amount": "200", "unit": "г"},
            {"name": "Соль", "amount": "", "unit": ""},
            {"name": "Перец", "amount": "", "unit": "щепотка"},
        ]

    def test_section_markers_are_omitted_without_dropping_ingredients(self):
        ingredients = ["Лаваш - 1 шт.", "*", "для соуса:", "Сливки - 50 мл"]

        assert parse_ingredients(ingredients) == [
            {"name": "Лаваш", "amount": "1", "unit": "шт."},
            {"name": "Сливки", "amount": "50", "unit": "мл"},
        ]

    def test_does_not_mutate_input(self):
        ingredients = ["Мука - 200 г", "Соль"]
        original = ingredients.copy()

        parse_ingredients(ingredients)

        assert ingredients == original

    def test_returns_list_of_dicts_with_expected_keys(self):
        result = parse_ingredients(["Мука - 200 г", "Соль"])

        assert isinstance(result, list)
        assert all(isinstance(item, dict) for item in result)
        assert all(set(item.keys()) == {"name", "amount", "unit"} for item in result)

    def test_amount_and_unit_are_strings(self):
        result = parse_ingredients(["Мука - 200 г"])

        assert isinstance(result[0]["amount"], str)
        assert isinstance(result[0]["unit"], str)
