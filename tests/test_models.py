"""Tests for Pydantic models — validation and serialization."""

import pytest
from pydantic import ValidationError

from src.models.action import Action, ActionType
from src.models.observation import Observation, VerifyChecks, VerifyResult
from src.models.result import AgentResponse
from src.models.task import TaskDecomposition


class TestAction:
    def test_navigate_action(self):
        action = Action(
            type=ActionType.NAVIGATE,
            value="https://amazon.com",
            reasoning="Need to go to Amazon to search for products",
        )
        assert action.type == ActionType.NAVIGATE
        assert action.value == "https://amazon.com"
        assert action.target is None

    def test_click_action(self):
        action = Action(
            type=ActionType.CLICK,
            target="button#search-submit",
            reasoning="Submit the search query",
        )
        assert action.type == ActionType.CLICK
        assert action.target == "button#search-submit"

    def test_type_action(self):
        action = Action(
            type=ActionType.TYPE,
            target="input[name='q']",
            value="wireless keyboard",
            reasoning="Enter search term",
        )
        assert action.value == "wireless keyboard"

    def test_extract_action(self):
        action = Action(
            type=ActionType.EXTRACT,
            extract_fields=["name", "price", "rating"],
            reasoning="Extract product information from results",
        )
        assert action.extract_fields == ["name", "price", "rating"]

    def test_action_requires_reasoning(self):
        with pytest.raises(ValidationError):
            Action(type=ActionType.CLICK)

    def test_all_action_types_exist(self):
        expected = {
            "navigate", "click", "type", "select", "scroll",
            "extract", "wait", "done", "fail",
        }
        actual = {at.value for at in ActionType}
        assert actual == expected


class TestObservation:
    def test_observation_with_tree(self):
        obs = Observation(
            url="https://amazon.com",
            title="Amazon",
            accessibility_tree={"role": "WebArea", "name": "Amazon", "children": []},
            timestamp=1.0,
            element_count=5,
        )
        assert obs.accessibility_tree is not None
        assert obs.element_count == 5

    def test_observation_with_html_fallback(self):
        obs = Observation(
            url="https://example.com",
            title="Example",
            cleaned_html="<button>Submit</button>",
            timestamp=1.0,
        )
        assert obs.accessibility_tree is None
        assert obs.cleaned_html is not None


class TestVerifyResult:
    def test_successful_verify(self):
        result = VerifyResult(
            success=True,
            checks=VerifyChecks(dom_changed=True),
        )
        assert result.success is True
        assert result.error is None

    def test_failed_verify(self):
        result = VerifyResult(
            success=False,
            checks=VerifyChecks(dom_changed=False, error_visible=True),
            error="Error message appeared on page",
        )
        assert result.success is False
        assert result.error is not None


class TestTaskDecomposition:
    def test_decomposition(self):
        decomp = TaskDecomposition(
            steps=["Navigate to Amazon", "Search for keyboard", "Extract results"],
            target_domain="amazon.com",
            expected_output="List of products with name, price, rating",
        )
        assert len(decomp.steps) == 3
        assert decomp.target_domain == "amazon.com"


class TestAgentResponse:
    def test_completed_response(self):
        resp = AgentResponse(
            status="completed",
            task="Search Amazon",
            extracted_data={"products": [{"name": "Keyboard", "price": "$25"}]},
            final_response="Found 1 product",
            reasoning_trace=[],
            total_steps=5,
        )
        assert resp.status == "completed"
        assert resp.total_steps == 5

    def test_failed_response(self):
        resp = AgentResponse(
            status="failed",
            task="Navigate to site",
            final_response="Could not reach the website",
            total_steps=3,
        )
        assert resp.status == "failed"
