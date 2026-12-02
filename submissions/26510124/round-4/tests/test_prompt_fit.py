"""The model desk refuses requests over 120,000 characters; the prompt must be cut before that, not rejected."""
import json
import unittest

from role_runtime import fit, model_view, INHERITED_MARK, PROMPT_LIMIT


class PromptFit(unittest.TestCase):
    def test_small_request_is_untouched(self):
        messages = [{'role': 'system', 'content': 's'}, {'role': 'user', 'content': 'a'+INHERITED_MARK+'{}'}, {'role': 'user', 'content': 'now'}]
        self.assertIs(fit(messages), messages)

    def test_duplicate_policy_goes_first_and_current_message_survives(self):
        policy = 'p'*70000
        messages = [{'role': 'system', 'content': 'WORLD'}, {'role': 'user', 'content': 'head'+INHERITED_MARK+policy},
                    {'role': 'user', 'content': 'Current:'+policy}]
        out = fit(messages)
        self.assertLessEqual(sum(len(m['content']) for m in out), PROMPT_LIMIT)
        self.assertEqual(out[0], messages[0]); self.assertEqual(out[-1], messages[-1])
        self.assertTrue(out[1]['content'].startswith('head')); self.assertNotIn(policy, out[1]['content'])
        self.assertIn(policy, messages[1]['content'])   # the caller's list is not changed

    def test_old_steps_then_long_middle_are_cut(self):
        messages = [{'role': 'system', 'content': 'WORLD'}, {'role': 'user', 'content': 'context'}]
        for n in range(6):
            messages += [{'role': 'assistant', 'content': 'step%d' % n}, {'role': 'user', 'content': 'x'*30000}]
        messages.append({'role': 'user', 'content': 'current'})
        out = fit(messages)
        self.assertLessEqual(sum(len(m['content']) for m in out), PROMPT_LIMIT)
        self.assertEqual(out[-1]['content'], 'current'); self.assertEqual(out[-3]['content'], 'step5')
        one = fit([messages[0], messages[1], {'role': 'user', 'content': 'y'*200000}, messages[-1]])
        self.assertLessEqual(sum(len(m['content']) for m in one), PROMPT_LIMIT)
        self.assertIn('cut to fit', one[2]['content'])

    def test_model_view_counts_finished_sales_and_keeps_open_ones(self):
        data = {'policy': {'a': 1}, 'reservations': [{'unit_id': 'u1', 'status': 'settled'}, {'unit_id': 'u2', 'status': 'reserved_unpaid'}],
                'reservation_lifecycle': {'units': [{'unit_id': 'u1', 'state': 'sold'}, {'unit_id': 'u2', 'state': 'reserved'}], 'alerts': []}}
        seen = json.loads(model_view(json.dumps(data)))
        self.assertEqual(seen['reservations'], [{'unit_id': 'u2', 'status': 'reserved_unpaid'}])
        self.assertEqual(seen['settled_reservations_not_listed'], 1)
        self.assertEqual(seen['reservation_lifecycle']['units'], [{'unit_id': 'u2', 'state': 'reserved'}])
        self.assertEqual(seen['reservation_lifecycle']['sold_units_not_listed'], 1)
        self.assertEqual(seen['policy'], {'a': 1})
        self.assertEqual(model_view('not json'), 'not json')


if __name__ == '__main__': unittest.main()
