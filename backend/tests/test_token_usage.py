import unittest

from backend.token_usage import LLMTokenUsage, RequestTokenUsage


class TokenUsageTests(unittest.TestCase):
    def test_single_invocation(self):
        usage = LLMTokenUsage(prompt_tokens=100, completion_tokens=20)
        self.assertEqual(usage.prompt_tokens, 100)
        self.assertEqual(usage.completion_tokens, 20)
        self.assertEqual(usage.total_tokens, 120)

        request = RequestTokenUsage()
        request.register(usage)

        self.assertEqual(request.llm_calls, 1)
        self.assertEqual(request.input_tokens, 100)
        self.assertEqual(request.output_tokens, 20)
        self.assertEqual(request.total_tokens, 120)

    def test_multiple_invocations(self):
        request = RequestTokenUsage()
        request.register(LLMTokenUsage(prompt_tokens=100, completion_tokens=20))
        request.register(LLMTokenUsage(prompt_tokens=150, completion_tokens=30))
        request.register(LLMTokenUsage(prompt_tokens=200, completion_tokens=50))

        self.assertEqual(request.llm_calls, 3)
        self.assertEqual(request.input_tokens, 450)
        self.assertEqual(request.output_tokens, 100)
        self.assertEqual(request.total_tokens, 550)
        self.assertEqual(request.input_tokens_subtotal, 450)
        self.assertEqual(request.output_tokens_subtotal, 100)

    def test_completely_missing_usage(self):
        missing_counts = LLMTokenUsage()
        self.assertIsNone(missing_counts.prompt_tokens)
        self.assertIsNone(missing_counts.completion_tokens)
        self.assertIsNone(missing_counts.total_tokens)

        for usage in (None, missing_counts):
            with self.subTest(usage=usage):
                request = RequestTokenUsage()
                request.register(usage)

                self.assertEqual(request.llm_calls, 1)
                self.assertIsNone(request.input_tokens)
                self.assertIsNone(request.output_tokens)
                self.assertIsNone(request.total_tokens)
                self.assertIsNone(request.input_tokens_subtotal)
                self.assertIsNone(request.output_tokens_subtotal)

    def test_missing_invocation_between_reported_invocations(self):
        request = RequestTokenUsage()
        request.register(LLMTokenUsage(prompt_tokens=100, completion_tokens=20))
        request.register()
        request.register(LLMTokenUsage(prompt_tokens=200, completion_tokens=50))

        self.assertEqual(request.llm_calls, 3)
        self.assertIsNone(request.input_tokens)
        self.assertIsNone(request.output_tokens)
        self.assertIsNone(request.total_tokens)
        self.assertEqual(request.input_tokens_subtotal, 300)
        self.assertEqual(request.output_tokens_subtotal, 70)

    def test_missing_input_preserves_complete_output(self):
        usage = LLMTokenUsage(completion_tokens=30)
        self.assertIsNone(usage.total_tokens)

        request = RequestTokenUsage()
        request.register(LLMTokenUsage(prompt_tokens=100, completion_tokens=20))
        request.register(usage)

        self.assertEqual(request.llm_calls, 2)
        self.assertIsNone(request.input_tokens)
        self.assertEqual(request.output_tokens, 50)
        self.assertIsNone(request.total_tokens)
        self.assertEqual(request.input_tokens_subtotal, 100)
        self.assertEqual(request.output_tokens_subtotal, 50)

    def test_missing_output_preserves_complete_input(self):
        usage = LLMTokenUsage(prompt_tokens=150)
        self.assertIsNone(usage.total_tokens)

        request = RequestTokenUsage()
        request.register(LLMTokenUsage(prompt_tokens=100, completion_tokens=20))
        request.register(usage)

        self.assertEqual(request.llm_calls, 2)
        self.assertEqual(request.input_tokens, 250)
        self.assertIsNone(request.output_tokens)
        self.assertIsNone(request.total_tokens)
        self.assertEqual(request.input_tokens_subtotal, 250)
        self.assertEqual(request.output_tokens_subtotal, 20)

    def test_zero_counts_are_known(self):
        usage = LLMTokenUsage(prompt_tokens=0, completion_tokens=0)
        self.assertEqual(usage.total_tokens, 0)

        request = RequestTokenUsage()
        request.register(usage)

        self.assertEqual(request.llm_calls, 1)
        self.assertEqual(request.input_tokens, 0)
        self.assertEqual(request.output_tokens, 0)
        self.assertEqual(request.total_tokens, 0)

    def test_reported_zero_subtotal_is_distinct_from_missing_counts(self):
        request = RequestTokenUsage()
        request.register(LLMTokenUsage(prompt_tokens=0))
        request.register()

        self.assertIsNone(request.input_tokens)
        self.assertIsNone(request.output_tokens)
        self.assertIsNone(request.total_tokens)
        self.assertEqual(request.input_tokens_subtotal, 0)
        self.assertIsNone(request.output_tokens_subtotal)

    def test_zero_invocations_have_known_zero_totals(self):
        request = RequestTokenUsage()

        self.assertEqual(request.llm_calls, 0)
        self.assertEqual(request.input_tokens, 0)
        self.assertEqual(request.output_tokens, 0)
        self.assertEqual(request.total_tokens, 0)
        self.assertEqual(request.input_tokens_subtotal, 0)
        self.assertEqual(request.output_tokens_subtotal, 0)

    def test_request_instances_are_independent(self):
        first = RequestTokenUsage()
        second = RequestTokenUsage()

        first.register(LLMTokenUsage(prompt_tokens=100, completion_tokens=20))
        second.register(LLMTokenUsage(prompt_tokens=50, completion_tokens=10))
        first.register()

        self.assertEqual(first.llm_calls, 2)
        self.assertIsNone(first.total_tokens)
        self.assertEqual(first.input_tokens_subtotal, 100)
        self.assertEqual(first.output_tokens_subtotal, 20)
        self.assertEqual(second.llm_calls, 1)
        self.assertEqual(second.input_tokens, 50)
        self.assertEqual(second.output_tokens, 10)
        self.assertEqual(second.total_tokens, 60)
