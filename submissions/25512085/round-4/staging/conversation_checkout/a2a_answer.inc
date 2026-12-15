            key = (task.id, task.context_id)
            message = context.message
            # A taskId-only continuation inherits the context from the SDK's server-side task.
            # Never pass an explicitly conflicting envelope into begin(): it could consume an offer.
            conflicting_envelope = ((message.task_id and message.task_id != task.id)
                                    or (message.context_id and message.context_id != task.context_id))
            single_text = (context.current_task is not None and message.task_id == task.id
                           and len(message.parts) == 1 and message.parts[0].HasField("text"))
            identified = isinstance(claim, str) and 0 < len(claim.strip()) <= 60 and len(claim) <= 60
            lease, accepted = (None, None) if conflicting_envelope else checkout_turns.begin(
                key, claim if identified else None, message.message_id, text, single_text, reply_by)
            confirmation_text = checkout_turns.confirmation_text(text)
            try:
                cancelled = None
                if accepted is not None:
                    answer = None
                    try:
                        answer = await asyncio.wait_for(
                            asyncio.to_thread(_issue_confirmed, toolbox, checkout_turns, lease, accepted),
                            timeout=max(0, reply_by - time.monotonic() - 1))
                    except asyncio.CancelledError as exc:
                        cancelled = exc
                    except Exception:
                        pass
                    if not answer or not answer.get("data") or not checkout_turns.live(lease):
                        answer = _checkout_status(checkout_turns.stop_issue(lease))
                    if cancelled is None:
                        try:
                            answer = await _checkout_response(up, checkout_turns, lease, answer,
                                                              new_text_part, new_data_part)
                        except asyncio.CancelledError as exc:
                            cancelled = exc
                            answer = _checkout_status(checkout_turns.stop_issue(lease))
                    checkout_turns.record_outcome(
                        lease, answer.get("checkout_outcome", "delivered"))
                elif conflicting_envelope or (lease is None and identified) or confirmation_text:
                    prior = None if conflicting_envelope else checkout_turns.prior_outcome(key, claim, text)
                    repeat = {"pending": _CHECKOUT_UNKNOWN, "unconfirmed": _CHECKOUT_UNKNOWN,
                              "delivered": _CHECKOUT_REPEAT}
                    answer = {"reply": repeat.get(prior, _NEW_QUOTE), "state": "input_required"}
                else:
                    remaining = reply_by - time.monotonic()
                    ev = Event("a2a", frm, text, data, task.id, hist)
                    ev.reply_by, ev.claim = reply_by, claim if identified else ""
                    if identified and lease is not None:
                        ev.checkout_turn = (checkout_turns, lease)
                    mind.deliver(ev)
                    try:
                        await asyncio.wait_for(asyncio.to_thread(ev.done.wait, max(0, remaining)),
                                               timeout=max(0, remaining))
                    except TimeoutError:
                        pass
                    finally:
                        answer = mind.finish_customer_wait(ev)
                    if answer is None or (lease is not None and not checkout_turns.live(lease)):
                        answer = {"reply": A2A_CHECKING, "state": "input_required"}
                state = answer.get("state") or "input_required"
                checkout = None
                if answer.get("checkout_ref"):
                    issued = answer["data"]
                    checkout = {"checkout_ref": answer["checkout_ref"], "sku": issued["sku"], "price": issued["price"],
                                "jwt_sha256": hashlib.sha256(issued["checkout_jwt"].encode("utf-8")).hexdigest(),
                                "outcome": "delivered"}
                elif answer.get("checkout_outcome"):
                    checkout = {"outcome": answer["checkout_outcome"]}
                quote = answer.get("_quote")
                visible = str(answer.get("reply") or "")
                if (lease is not None and lease.get("superseded") and not quote
                        and accepted is None and not confirmation_text and state == "input_required"):
                    visible += "\n이전 견적은 종료됐습니다. 구매하려면 새 견적을 요청해 주세요."
                log_claim, log_text, log_reply = checkout_turns.log_fields(
                    str(claim)[:60] if claim else None, text, visible, quote)
                talk_seen(root, toolbox.ctx, log_claim, log_text, log_reply, "mind",
                          task_id=task.id, checkout=checkout, state=state,
                          elapsed_ms=max(0, round((time.monotonic()-reply_by+A2A_WAIT)*1000)))
                if lease is not None:
                    if confirmation_text:
                        hist.append({"them": log_text})
                    else:
                        hist.append({"them": text, "data": _model_safe(data)} if data is not None else {"them": text})
                    hist.append({"you": log_reply,
                                 "data": None if checkout else _model_safe(answer.get("data"))})
                    while len(histories) > 300:
                        histories.pop(next(iter(histories)))
                if cancelled is not None:
                    raise cancelled
                if accepted is not None:
                    return  # _checkout_response owns all confirmation-path SDK writes.
                msg = up.new_agent_message(parts=[new_text_part(visible)])
                if answer.get("data") is not None:
                    await up.add_artifact(parts=[new_data_part(answer["data"])], name="data")
                if state == "completed":
                    await up.complete(msg)
                elif state == "rejected":
                    await up.reject(msg)
                else:
                    await up.requires_input(msg)
                    # A failed send must not leave a live offer.
                    if quote:
                        checkout_turns.publish(lease, quote)
            finally:
                checkout_turns.finish(lease)
