from dataclasses import dataclass


@dataclass(frozen=True)
class LLMTokenUsage:
    """Token counts reported for a single LLM invocation."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None

    @property
    def total_tokens(self) -> int | None:
        if self.prompt_tokens is None or self.completion_tokens is None:
            return None
        return self.prompt_tokens + self.completion_tokens


class RequestTokenUsage:
    """Accumulate complete totals and reported subtotals for one request.

    Each complete total requires a count from every registered invocation.
    An empty request has zero tokens. A subtotal for a nonempty request is
    unknown when no invocation reported the corresponding count.
    """

    def __init__(self) -> None:
        self._llm_calls = 0
        self._input_reports = 0
        self._output_reports = 0
        self._input_tokens_subtotal = 0
        self._output_tokens_subtotal = 0

    def register(self, usage: LLMTokenUsage | None = None) -> None:
        """Register one invocation, including a stream with multiple chunks."""
        self._llm_calls += 1
        if usage is None:
            return

        if usage.prompt_tokens is not None:
            self._input_tokens_subtotal += usage.prompt_tokens
            self._input_reports += 1
        if usage.completion_tokens is not None:
            self._output_tokens_subtotal += usage.completion_tokens
            self._output_reports += 1

    @property
    def llm_calls(self) -> int:
        return self._llm_calls

    @property
    def input_tokens(self) -> int | None:
        if self._input_reports == self._llm_calls:
            return self._input_tokens_subtotal
        return None

    @property
    def output_tokens(self) -> int | None:
        if self._output_reports == self._llm_calls:
            return self._output_tokens_subtotal
        return None

    @property
    def total_tokens(self) -> int | None:
        input_tokens = self.input_tokens
        output_tokens = self.output_tokens
        if input_tokens is None or output_tokens is None:
            return None
        return input_tokens + output_tokens

    @property
    def input_tokens_subtotal(self) -> int | None:
        if self._llm_calls and self._input_reports == 0:
            return None
        return self._input_tokens_subtotal

    @property
    def output_tokens_subtotal(self) -> int | None:
        if self._llm_calls and self._output_reports == 0:
            return None
        return self._output_tokens_subtotal
