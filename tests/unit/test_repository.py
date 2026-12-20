import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from recommender.retrieval.repository import (
    RestaurantDataError,
    RestaurantRepository,
    chain_key,
)


def test_lists_are_sorted_and_groups_need_more_than_one_area(make):
    repository = RestaurantRepository(
        [
            make(area="Koramangala 5th Block", cuisines=["Thai", "Cafe"]),
            make(area="Koramangala"),
            make(area="BTM"),
        ]
    )
    assert repository.areas == ["BTM", "Koramangala", "Koramangala 5th Block"]
    assert repository.area_groups == ["Koramangala"]
    assert repository.cuisines == ["Cafe", "Italian", "Thai"]
    assert repository.group_of("Koramangala 5th Block") == "Koramangala"
    assert repository.group_of("BTM") is None
    assert repository.group_of("Delhi") is None


def test_get_by_id_and_missing_values(make):
    repository = RestaurantRepository([make(rating=None, cost_for_two=None), make()])
    restaurant = repository.get("r_000")
    assert restaurant.rating is None and restaurant.cost_for_two is None
    assert repository.get("r_unknown") is None


def test_changing_a_result_does_not_change_the_shared_data(make):
    repository = RestaurantRepository([make()])
    repository.get("r_000").cuisines.append("Chinese")
    assert repository.get("r_000").cuisines == ["Italian"]


def test_missing_file_names_the_command(tmp_path):
    with pytest.raises(RestaurantDataError, match="recommender.ingestion.pipeline"):
        RestaurantRepository.load(tmp_path / "restaurants.parquet")


@pytest.mark.parametrize("kind", ["damaged", "old schema"])
def test_unusable_file_names_the_command(tmp_path, kind):
    path = tmp_path / "restaurants.parquet"
    if kind == "damaged":
        path.write_bytes(b"not parquet")
    else:
        pq.write_table(pa.table({"restaurant_id": ["r_1"], "name": ["A"]}), path)
    with pytest.raises(RestaurantDataError, match="recommender.ingestion.pipeline"):
        RestaurantRepository.load(path)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Cafe Mingo?s", "Cafe Mingo’s"),
        ("4 States", "4-States"),
        ("AQNI", "Aqni"),
        ("Café Felix", "Cafe Felix"),
        ("Cafe Coffee Day The Square", "Cafe Coffee Day"),
        ("McDonald's Play Place", "McDonald's"),
    ],
)
def test_e3_20_chain_names_that_match(one, other):
    assert chain_key(one) == chain_key(other)


def test_e3_20_unrelated_names_stay_apart():
    assert chain_key("Empire Restaurant") != chain_key("Biryani Empire")
    assert chain_key("!!!") != chain_key("???")
