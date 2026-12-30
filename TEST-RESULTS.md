# Test Results

| Item | Value |
|---|---|
| **Status** | ✅ ALL PASSED |
| **Version** | v1.64.0 |
| **Date** | 2026-12-30 03:13:08 UTC |
| **Platform** | Python 3.10.12 / Linux 5.15.0-202-generic x86_64 |
| **Results** | 3547 passed  / 1 skipped in 1016.74s |
| **Version Check** | ✅ OK |
| **Bandit (source security)** | Bandit: OK (HIGH 0, MEDIUM 0, gated LOW 8/8; 9 LOW total, 1 owned by the except-ratchet sweep) |
| **SBOM** | ✅ 60 components (CycloneDX 1.5, sbom.cdx.json) |
| **Vendored mcp_graylog** | mcp_graylog: OK - vendored 1.15.0 is the published version. |

## Test Output

```
============================= test session starts ==============================
collecting ... collected 3548 items

tests/test_aggregate_by_input.py::test_a_count_still_counts_every_message PASSED
tests/test_aggregate_by_input.py::test_figures_per_input_leave_out_what_has_no_input PASSED
tests/test_aggregate_by_input.py::test_another_refusal_is_not_asked_again PASSED
tests/test_aggregate_by_input.py::test_every_grouping_by_input_goes_through_it PASSED
tests/test_ai.py::test_vendored_file_is_the_manifest_version PASSED
tests/test_ai.py::test_it_loads_on_this_python PASSED
tests/test_ai.py::test_status_says_why_when_it_cannot_load 2026-12-30 11:13:57 [warning  ] mcp_graylog could not be loaded; its tools are unavailable error='mcp_graylog could not be loaded on Python 3.10: SyntaxError: f-string expression part cannot include a backslash'
PASSED
tests/test_ai.py::test_wildcard_queries_never_reach_mcp_graylog PASSED
tests/test_ai.py::test_heavy_mcp_graylog_tools_are_opt_in PASSED
tests/test_ai.py::test_the_aggregating_mcp_graylog_statistics_tools_are_on_by_default PASSED
tests/test_ai.py::test_one_mcp_graylog_call_is_stopped_at_its_time_limit PASSED
tests/test_ai.py::test_event_tools_are_offered_and_search_events_gets_the_long_range 2026-12-30 11:13:57 [info     ] AI tool failed                 channel=chat error='Failed to search events: Network error: All connection attempts failed' tool=search_events
PASSED
tests/test_ai.py::test_lookback_is_capped PASSED
tests/test_ai.py::test_own_tools_work_without_mcp_graylog PASSED
tests/test_ai.py::test_mcp_graylog_import_is_contained PASSED
tests/test_ai.py::test_stand_in_is_not_installed_when_the_sdk_exists PASSED
tests/test_ai.py::test_range_hours[now-15m-now-0.25] PASSED
tests/test_ai.py::test_range_hours[now-24h-now-24] PASSED
tests/test_ai.py::test_range_hours[2 hours ago-now-2] PASSED
tests/test_ai.py::test_range_hours[2026-11-19T00:00:00Z-2026-11-19T06:00:00Z-6] PASSED
tests/test_ai.py::test_range_hours[now-1w-now-168] PASSED
tests/test_ai.py::test_range_hours[yesterday-now-None] PASSED
tests/test_ai.py::test_range_hours[now-5x-now-None] PASSED
tests/test_ai.py::test_call_tool_refuses_unknown_tool_args_and_narrows_long_ranges 2026-12-30 11:13:58 [info     ] AI tool failed                 channel=chat error='All connection attempts failed' tool=count_messages
2026-12-30 11:13:58 [info     ] AI tool failed                 channel=chat error='All connection attempts failed' tool=count_messages
PASSED
tests/test_ai.py::test_top_values_is_exact_and_validates_the_field 2026-12-30 11:13:58 [info     ] Data Node list not readable    error='All connection attempts failed'
2026-12-30 11:13:58 [info     ] Graylog field list not readable; bare words left as they are error='All connection attempts failed' server=http://127.0.0.1:1
2026-12-30 11:13:58 [info     ] Graylog field types not readable; message and full_message treated as full text error='All connection attempts failed' server=http://127.0.0.1:1
2026-12-30 11:13:58 [info     ] AI tool failed                 channel=chat error='field: a Graylog field name, e.g. source_ip' tool=top_values
PASSED
tests/test_ai.py::test_results_too_big_are_kept_and_paged_not_cut 2026-12-30 11:13:58 [info     ] AI tool failed                 channel=chat error='result_id: unknown or expired (results are kept 30 minutes); run the tool again' tool=read_result
PASSED
tests/test_ai.py::test_parse_reply_native_text_and_think PASSED
tests/test_ai.py::test_check_url_private_first PASSED
tests/test_ai.py::test_budget PASSED
tests/test_ai.py::test_tool_round_then_answer_and_audit PASSED
tests/test_ai.py::test_rounds_run_out_then_a_forced_answer PASSED
tests/test_ai.py::test_empty_answer_is_asked_again_then_reported PASSED
tests/test_ai.py::test_an_empty_answer_recovered_by_a_retry_is_kept PASSED
tests/test_ai.py::test_a_reply_of_only_follow_up_questions_is_asked_again PASSED
tests/test_ai.py::test_a_loop_stop_with_nothing_written_is_asked_again PASSED
tests/test_ai.py::test_a_looping_answer_with_text_is_kept_and_not_retried PASSED
tests/test_ai.py::test_data_block_cannot_be_closed_from_inside PASSED
tests/test_ai.py::test_budget_stops_the_chat PASSED
tests/test_ai.py::test_a_cut_off_answer_is_continued PASSED
tests/test_ai.py::test_an_answer_still_cut_off_says_so PASSED
tests/test_ai.py::test_an_answer_goes_on_after_the_page_is_left 2026-12-30T03:14:00.513631Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:00.514786Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:00.863986Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice question=how many?' ip=127.0.0.1 user=-
PASSED
tests/test_ai.py::test_stop_ends_an_answer_left_running 2026-12-30T03:14:03.649237Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:03.651270Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:03.897708Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice question=how many?' ip=127.0.0.1 user=-
2026-12-30T03:14:03.934740Z [info     ] Audit                          action=ai_chat_stopped detail='conversation=1' ip=127.0.0.1 user=-
PASSED
tests/test_ai.py::test_chat_page_wiring PASSED
tests/test_ai.py::test_mcp_methods PASSED
tests/test_ai.py::test_token_headers_and_rate PASSED
tests/test_ai.py::test_mcp_endpoint_gates 2026-12-30T03:14:05.114540Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:05.115638Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:05.202827Z [warning  ] MCP token refused              ip=testclient reason='no allowed role' server=s1
PASSED
tests/test_ai.py::test_settings_secret_and_locality 2026-12-30T03:14:06.019266Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:06.020311Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:06.123757Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=m llm[m]=openai:http://10.0.0.5:8080/v1:m:external=False' ip=testclient user=localadmin
2026-12-30T03:14:06.191552Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=m llm[m]=openai:http://10.0.0.5:8080/v1:m:external=False' ip=testclient user=localadmin
2026-12-30T03:14:06.278180Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=m llm[m]=openai:https://api.example.com/v1:m:external=True' ip=testclient user=localadmin
2026-12-30T03:14:06.279773Z [info     ] Audit                          action=ai_external_llm_allowed detail='llm=m url=https://api.example.com/v1' ip=testclient user=localadmin
2026-12-30T03:14:06.322760Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=m llm[m]=openai:http://10.0.0.5:8080/v1:m:external=True' ip=testclient user=localadmin
2026-12-30T03:14:06.427921Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=m llm[m]=openai:http://10.0.0.6:8080/v1:m:external=True' ip=testclient user=localadmin
2026-12-30T03:14:06.478257Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=m llm[m]=openai:http://10.0.0.6:8080/v1:m:external=True' ip=testclient user=localadmin
2026-12-30T03:14:06.511558Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=m llm[m]=openai:http://10.0.0.6:8080/v1:m:external=True' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_chat_needs_graylog_signin_and_conversations_are_private 2026-12-30T03:14:07.429071Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:07.429899Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_markdown_renderer_escapes_before_formatting PASSED
tests/test_ai.py::test_streamed_text_resets_when_a_round_turns_into_tool_calls PASSED
tests/test_ai.py::test_a_continuation_streams_onto_the_text_already_shown PASSED
tests/test_ai.py::test_stream_client_assembles_text_tool_calls_and_usage PASSED
tests/test_ai.py::test_stream_falls_back_to_a_plain_request_when_refused 2026-12-30T03:14:07.896664Z [info     ] LLM server refused a streamed request; using plain requests error='stream not supported'
PASSED
tests/test_ai.py::test_stream_dropped_mid_reply_is_an_llm_error PASSED
tests/test_ai.py::test_a_long_streamed_answer_is_not_cut_by_the_envelope_bytes PASSED
tests/test_ai.py::test_streamed_text_and_runaway_bytes_are_still_capped PASSED
tests/test_ai.py::test_live_text_hides_unfinished_think_and_text_tool_calls PASSED
tests/test_ai.py::test_each_query_is_kept_with_the_range_it_ran_with PASSED
tests/test_ai.py::test_a_recorded_query_holds_no_log_text PASSED
tests/test_ai.py::test_stored_queries_link_to_the_same_search_in_graylog 2026-12-30T03:14:13.901716Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:13.902545Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:13.942266Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice question=how many?' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_rename_and_search_conversations 2026-12-30T03:14:14.749039Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:14.749959Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:14.926938Z [info     ] Audit                          action=ai_conversation_renamed detail='conversation=1 title=sshd failures' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_a_question_left_unanswered_can_be_answered_once 2026-12-30T03:14:15.770426Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:15.771355Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:15.815802Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice retry=1 question=Q2' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_an_old_database_gets_the_calls_column PASSED
tests/test_ai.py::test_chat_page_wiring_134 PASSED
tests/test_ai.py::test_conversation_markdown_and_day_groups PASSED
tests/test_ai.py::test_a_page_that_comes_back_reads_the_answer_written_so_far 2026-12-30T03:14:17.162932Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:17.165644Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:17.348965Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice question=how many?' ip=127.0.0.1 user=-
PASSED
tests/test_ai.py::test_number_columns_are_right_aligned_and_do_not_wrap PASSED
tests/test_ai.py::test_a_tool_that_does_not_report_its_range_gets_it_from_its_arguments PASSED
tests/test_ai.py::test_another_users_running_conversation_reads_as_not_found 2026-12-30T03:14:19.812439Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:19.814596Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_stop_and_delete_cancel_on_the_event_loop PASSED
tests/test_ai.py::test_an_answer_that_cannot_be_stored_ends_the_run 2026-12-30T03:14:20.590517Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:20.591247Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:20.621260Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice question=how many?' ip=testclient user=localadmin
2026-12-30T03:14:20.622996Z [warning  ] AI answer could not be stored  conversation=1 error='database is locked'
2026-12-30T03:14:20.623328Z [warning  ] AI chat ended without an answer conversation=1 error='The answer could not be stored: database is locked'
PASSED
tests/test_ai.py::test_an_absurd_range_from_the_model_does_not_end_the_answer PASSED
tests/test_ai.py::test_stream_assembly_survives_odd_servers PASSED
tests/test_ai.py::test_a_400_that_plain_requests_also_get_keeps_streaming_on PASSED
tests/test_ai.py::test_chat_page_review_fixes_wiring PASSED
tests/test_ai.py::test_tool_numbers_are_kept_within_the_schema PASSED
tests/test_ai.py::test_mcp_limits_batches_bodies_unknown_servers_and_refused_tokens 2026-12-30T03:14:21.334641Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:21.335685Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:21.362781Z [warning  ] MCP token refused              ip=testclient reason='no allowed role' server=s1
PASSED
tests/test_ai.py::test_stream_client_sends_reasoning_as_it_grows_and_all_of_it_before_the_answer PASSED
tests/test_ai.py::test_reasoning_inside_think_tags_in_content_is_shown_too PASSED
tests/test_ai.py::test_run_chat_streams_each_requests_reasoning_and_replaces_the_last_one PASSED
tests/test_ai.py::test_a_page_that_comes_back_gets_the_reasoning_so_far PASSED
tests/test_ai.py::test_split_followups[24 \u5c0f\u6642\u5167 3 \u500b IP\u3002\n\n| ip | n |\n|---|---|\n| a | 2 |\n\n[[follow-up]]\n- \u9019\u4e9b IP \u8a66\u4e86\u54ea\u4e9b\u5e33\u865f\uff1f\n2. \u904e\u53bb 7 \u5929\u7684\u8da8\u52e2\u5462\uff1f\n\u300c\u54ea\u500b\u4e3b\u6a5f\u88ab\u8a66\u6700\u591a\u6b21\uff1f\u300d\n-24 \u5c0f\u6642\u5167 3 \u500b IP\u3002\n\n| ip | n |\n|---|---|\n| a | 2 |-qs0] PASSED
tests/test_ai.py::test_split_followups[A.\n**[[Follow-ups]]**\n1) q1?\n1) q1?\n\n2) q2?\n3) q3?\n4) q4?-A.-qs1] PASSED
tests/test_ai.py::test_split_followups[A.\n### [[ follow up ]]\uff1a\n* xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\n* ok?-A.-qs2] PASSED
tests/test_ai.py::test_split_followups[No marker, a [[link]] in text.\n- not a suggestion-No marker, a [[link]] in text.\n- not a suggestion-qs3] PASSED
tests/test_ai.py::test_split_followups[A.\n[[follow-up]]-A.-qs4] PASSED
tests/test_ai.py::test_the_marker_never_shows_while_the_answer_streams PASSED
tests/test_ai.py::test_rule_asks_for_suggestions_in_the_page_language PASSED
tests/test_ai.py::test_run_chat_returns_suggestions_apart_from_the_answer PASSED
tests/test_ai.py::test_a_cut_off_answer_offers_no_suggestions PASSED
tests/test_ai.py::test_suggestions_are_stored_and_read_back 2026-12-30T03:14:23.293327Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:23.294290Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:23.332775Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice question=how many?' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_an_old_database_gets_the_followups_column PASSED
tests/test_ai.py::test_page_offers_the_suggestions_under_the_last_answer_only PASSED
tests/test_ai.py::test_a_silent_model_server_is_reported_and_then_cleared[headers] PASSED
tests/test_ai.py::test_a_silent_model_server_is_reported_and_then_cleared[body] PASSED
tests/test_ai.py::test_a_queued_request_is_reported_although_the_server_sends_an_empty_chunk PASSED
tests/test_ai.py::test_a_server_that_answers_at_once_gives_no_wait_notice PASSED
tests/test_ai.py::test_a_failing_wait_notice_never_fails_the_request 2026-12-30T03:14:24.495047Z [warning  ] LLM wait notice failed         error='page gone'
PASSED
tests/test_ai.py::test_run_chat_shows_the_wait_and_gives_the_phase_line_back PASSED
tests/test_ai.py::test_the_page_names_the_wait PASSED
tests/test_ai.py::test_the_chat_never_makes_the_page_scroll PASSED
tests/test_ai.py::test_opening_the_query_list_brings_it_to_the_top PASSED
tests/test_ai.py::test_the_chat_draws_its_blocks_apart PASSED
tests/test_ai.py::test_static_files_are_revalidated PASSED
tests/test_ai.py::test_a_notice_colours_only_its_own_icon PASSED
tests/test_ai.py::test_the_settings_are_framed_sections PASSED
tests/test_ai.py::test_a_range_that_spans_days_names_the_day_at_both_ends PASSED
tests/test_ai.py::test_a_diagram_the_preview_cannot_draw_is_sent_back_to_the_model_once PASSED
tests/test_ai.py::test_a_new_conversation_gets_a_whole_word_title_on_the_page_and_in_the_db 2026-12-30T03:14:25.845723Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:25.846701Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:25.881845Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice question=Which sources did the firewall block in the last 24 hours? Anything that looks like a port scan?' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_chart_ideas_come_apart_from_the_next_questions PASSED
tests/test_ai.py::test_the_chart_marker_never_shows_while_the_answer_streams PASSED
tests/test_ai.py::test_chart_ideas_are_stored_and_shown_under_the_last_answer 2026-12-30T03:14:26.555217Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:26.556197Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:26.592868Z [info     ] Audit                          action=ai_chat detail='conversation=1 server=s1 llm=m graylog_user=alice question=x' ip=testclient user=localadmin
PASSED
tests/test_ai.py::test_every_prompt_idea_has_its_text_in_every_language PASSED
tests/test_ai.py::test_the_prompt_ideas_button_is_an_icon_left_of_send PASSED
tests/test_ai.py::test_a_table_cell_with_a_pipe_in_code_keeps_the_table_in_shape PASSED
tests/test_ai.py::test_the_preview_and_the_summary_split_table_rows_like_the_page PASSED
tests/test_ai.py::test_chart_kinds_are_named_in_the_answer_language_and_taiwan_terms_are_kept PASSED
tests/test_ai.py::test_an_empty_json_reply_is_no_answer PASSED
tests/test_ai.py::test_a_bare_json_tool_call_is_a_tool_call PASSED
tests/test_ai.py::test_run_chat_asks_again_after_an_empty_json_reply PASSED
tests/test_ai.py::test_run_chat_never_shows_a_lone_empty_json PASSED
tests/test_ai.py::test_a_flat_json_tool_call_runs_only_for_an_offered_tool PASSED
tests/test_ai.py::test_run_chat_runs_a_flat_json_tool_call PASSED
tests/test_ai.py::test_the_graylog_account_can_be_switched_once_signed_in PASSED
tests/test_ai.py::test_nested_lists_numbers_and_code_inside_an_item_render_as_written PASSED
tests/test_ai_136.py::test_reasoning_loops_are_caught PASSED
tests/test_ai_136.py::test_tables_html_and_lists_are_not_loops PASSED
tests/test_ai_136.py::test_a_looping_answer_is_cut_to_its_first_copy PASSED
tests/test_ai_136.py::test_the_watch_checks_only_every_few_hundred_characters PASSED
tests/test_ai_136.py::test_same_call_whatever_the_key_order PASSED
tests/test_ai_136.py::test_a_small_result_is_unchanged PASSED
tests/test_ai_136.py::test_a_big_result_becomes_a_valid_view_with_a_summary PASSED
tests/test_ai_136.py::test_text_results_come_in_pages PASSED
tests/test_ai_136.py::test_kept_results_expire PASSED
tests/test_ai_136.py::test_aggregate_builds_the_graylog_request PASSED
tests/test_ai_136.py::test_aggregate_coarsens_time_buckets_and_caps_rows 2026-12-30T03:14:28.509431Z [info     ] AI tool failed                 channel=chat error='group_by: 1 to 3 fields, e.g. ["user_name", "source_ip:5"] or ["timestamp:1h", "event_outcome"]' tool=aggregate
2026-12-30T03:14:28.521557Z [info     ] AI tool failed                 channel=chat error="metrics: 'median:x' is not one of count, count:<field>, card:<field>, min:<field>, max:<field>, sum:<field>, avg:<field>, latest:<field>, stddev:<field>, p95:<field>" tool=aggregate
PASSED
tests/test_ai_136.py::test_aggregate_says_when_a_metric_field_is_missing PASSED
tests/test_ai_136.py::test_summarize_reads_pages_and_merges_patterns PASSED
tests/test_ai_136.py::test_paging_past_graylogs_window_is_refused PASSED
tests/test_ai_136.py::test_profile_reads_the_server_and_honours_the_setting PASSED
tests/test_ai_136.py::test_unknown_context_is_assumed_not_fatal PASSED
tests/test_ai_136.py::test_token_estimate_counts_cjk_heavier PASSED
tests/test_ai_136.py::test_a_small_context_gets_fewer_tools_and_smaller_results PASSED
tests/test_ai_136.py::test_a_result_says_which_of_its_addresses_are_the_sites_own PASSED
tests/test_ai_136.py::test_repeated_tool_calls_are_not_run_again PASSED
tests/test_ai_136.py::test_a_reasoning_loop_is_stopped_and_asked_again_once PASSED
tests/test_ai_136.py::test_a_looping_answer_is_kept_up_to_the_repeat PASSED
tests/test_ai_136.py::test_history_keeps_the_newest_turns_and_lists_older_questions PASSED
tests/test_ai_136.py::test_a_single_server_config_becomes_the_first_server_and_is_written_back PASSED
tests/test_ai_136.py::test_limits_site_server_and_user PASSED
tests/test_ai_136.py::test_pins_are_capped_listed_first_and_kept_by_the_prune PASSED
tests/test_ai_136.py::test_messages_convert_to_the_claude_shape PASSED
tests/test_ai_136.py::test_claude_request_choices PASSED
tests/test_ai_136.py::test_a_claude_tool_round_through_the_real_sdk PASSED
tests/test_ai_136.py::test_private_keys_never_reach_an_openai_server PASSED
tests/test_ai_136.py::test_several_llm_servers_are_saved_with_their_keys 2026-12-30T03:14:36.349505Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:36.350372Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:36.458722Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=local llm[local]=openai:http://10.0.0.5:8080/v1:q:external=False llm[claude]=anthropic:https://api.anthropic.com:claude-opus-5-5:external=True' ip=testclient user=localadmin
2026-12-30T03:14:36.459614Z [info     ] Audit                          action=ai_external_llm_allowed detail='llm=claude url=https://api.anthropic.com' ip=testclient user=localadmin
2026-12-30T03:14:36.519749Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=local llm[local]=openai:http://10.0.0.5:8080/v1:q:external=False llm[Claude Opus]=anthropic:https://api.anthropic.com:claude-opus-5-5:external=True' ip=testclient user=localadmin
2026-12-30T03:14:36.520580Z [info     ] Audit                          action=ai_external_llm_allowed detail='llm=Claude Opus url=https://api.anthropic.com' ip=testclient user=localadmin
2026-12-30T03:14:36.578620Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=local llm[local]=openai:http://10.0.0.6:8080/v1:q:external=False llm[Claude Opus]=anthropic:https://api.anthropic.com:claude-opus-5-5:external=True' ip=testclient user=localadmin
PASSED
tests/test_ai_136.py::test_chat_refuses_an_unknown_llm_and_pins_are_capped 2026-12-30T03:14:37.772143Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:37.773017Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:37.817837Z [info     ] Audit                          action=ai_conversation_pinned detail='conversation=1 pinned=True' ip=testclient user=localadmin
2026-12-30T03:14:37.833587Z [info     ] Audit                          action=ai_conversation_pinned detail='conversation=2 pinned=True' ip=testclient user=localadmin
2026-12-30T03:14:37.851528Z [info     ] Audit                          action=ai_conversation_pinned detail='conversation=3 pinned=True' ip=testclient user=localadmin
2026-12-30T03:14:37.864793Z [info     ] Audit                          action=ai_conversation_pinned detail='conversation=4 pinned=True' ip=testclient user=localadmin
2026-12-30T03:14:37.876948Z [info     ] Audit                          action=ai_conversation_pinned detail='conversation=5 pinned=True' ip=testclient user=localadmin
PASSED
tests/test_ai_136.py::test_preview_is_sandboxed_and_only_the_owners 2026-12-30T03:14:38.505042Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:38.506509Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai_136.py::test_bundled_mermaid_matches_its_manifest PASSED
tests/test_ai_136.py::test_a_stopped_question_is_marked_for_the_model_until_it_is_answered PASSED
tests/test_ai_136.py::test_stopped_at_is_stored_and_read_back PASSED
tests/test_ai_136.py::test_the_dashboard_uses_the_look_of_jt_glogarch PASSED
tests/test_ai_136.py::test_the_dashboard_follows_the_page_theme PASSED
tests/test_ai_136.py::test_the_answer_may_use_a_quarter_of_the_reported_context PASSED
tests/test_ai_136.py::test_preview_blocks_while_the_answer_is_written PASSED
tests/test_ai_136.py::test_live_preview_is_the_owners_running_answer_only 2026-12-30T03:14:39.671834Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:39.673254Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai_136.py::test_page_side_of_folding_live_preview_and_the_splitter PASSED
tests/test_ai_136.py::test_markdown_preview_is_escaped_and_follows_the_theme 2026-12-30T03:14:40.622836Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:40.623637Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai_136.py::test_the_conversation_list_shows_more_on_request 2026-12-30T03:14:41.845566Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:41.846568Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai_136.py::test_chinese_answers_are_told_to_write_taiwan_usage PASSED
tests/test_ai_136.py::test_a_limited_account_reads_messages_stream_by_stream 2026-12-30T03:14:42.101671Z [info     ] Unique total not counted       error='All connection attempts failed'
2026-12-30T03:14:42.198808Z [info     ] Unique total not counted       error='All connection attempts failed'
PASSED
tests/test_ai_136.py::test_a_limited_account_with_no_stream_is_told_why 2026-12-30T03:14:42.253126Z [info     ] AI tool failed                 channel=chat error='Graylog: this account may read no stream, so no message can be read (the Graylog account this question reads as lacks this permission. A Graylog administrator can share the streams to search with it (Viewer), or sign in with an administrator account)' tool=sample_messages
PASSED
tests/test_ai_136.py::test_a_refusal_says_what_the_account_lacks PASSED
tests/test_ai_137.py::test_call_record_keeps_list_arguments_as_lists PASSED
tests/test_ai_137.py::test_old_records_with_str_lists_still_make_charts PASSED
tests/test_ai_137.py::test_a_cut_str_list_makes_no_chart PASSED
tests/test_ai_137.py::test_kind_follows_the_shape[args0-timeseries] PASSED
tests/test_ai_137.py::test_kind_follows_the_shape[args1-timeseries] PASSED
tests/test_ai_137.py::test_kind_follows_the_shape[args2-bar] PASSED
tests/test_ai_137.py::test_kind_follows_the_shape[args3-table] PASSED
tests/test_ai_137.py::test_kind_follows_the_shape[args4-table] PASSED
tests/test_ai_137.py::test_kind_follows_the_shape[args5-table] PASSED
tests/test_ai_137.py::test_kind_follows_the_shape[args6-table] PASSED
tests/test_ai_137.py::test_only_successful_chartable_calls_with_a_range_become_specs PASSED
tests/test_ai_137.py::test_the_same_question_twice_is_one_chart_the_later PASSED
tests/test_ai_137.py::test_rerun_uses_the_same_tool_code_and_the_recorded_range PASSED
tests/test_ai_137.py::test_rerun_failure_is_said_not_raised PASSED
tests/test_ai_137.py::test_time_series_per_value_keeps_the_biggest_and_says_how_many_were_left PASSED
tests/test_ai_137.py::test_bar_table_and_number_widgets PASSED
tests/test_ai_137.py::test_metrics_map_to_graylog_series PASSED
tests/test_ai_137.py::test_dashboard_widgets_map_to_search_types_and_titles PASSED
tests/test_ai_137.py::test_dashboard_range_choices PASSED
tests/test_ai_137.py::test_dashboard_with_no_known_chart_is_refused PASSED
tests/test_ai_137.py::test_summary_json_is_validated_and_chart_ids_filtered PASSED
tests/test_ai_137.py::test_numbers_and_addresses_not_in_the_sources_are_listed PASSED
tests/test_ai_137.py::test_an_address_at_the_end_of_a_sentence_is_still_an_address PASSED
tests/test_ai_137.py::test_rerun_values_count_as_sources PASSED
tests/test_ai_137.py::test_sections_put_charts_under_their_findings_and_end_with_the_queries PASSED
tests/test_ai_137.py::test_summary_page_escapes_the_model_text PASSED
tests/test_ai_137.py::test_report_template_renders_text_sections_escaped PASSED
tests/test_ai_137.py::test_table_cells_show_iso_times_in_local_time PASSED
tests/test_ai_137.py::test_cover_does_not_repeat_the_subtitle_as_title PASSED
tests/test_ai_137.py::test_query_parameters_count_as_sources PASSED
tests/test_ai_137.py::test_timeline_time_formats PASSED
tests/test_ai_137.py::test_timeline_svg_escapes_labels_and_draws_bars_and_points PASSED
tests/test_ai_137.py::test_dialog_titles_follow_the_language PASSED
tests/test_ai_137.py::test_charts_of_an_answer_are_only_the_owners 2026-12-30T03:14:43.807046Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:43.808082Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai_137.py::test_dashboard_route_checks_then_creates_as_the_user_and_audits 2026-12-30T03:14:44.449761Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:44.451241Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:44.556741Z [info     ] Audit                          action=ai_graylog_dashboard_created detail='message=2 server=s1 graylog_user=gl-user dashboard=aaaaaaaaaaaaaaaaaaaaaaaa widgets=1 range=1d title=t' ip=testclient user=localadmin
2026-12-30T03:14:44.572784Z [info     ] Graylog dashboard from an AI answer failed error='Graylog refused the dashboard (HTTP 403): no permission' server=s1
2026-12-30T03:14:44.573349Z [warning  ] Audit                          action=ai_graylog_dashboard_failed detail='message=2 server=s1 graylog_user=gl-user error=Graylog refused the dashboard (HTTP 403): no permission' ip=testclient user=localadmin
PASSED
tests/test_ai_137.py::test_dashboard_refuses_charts_of_two_servers 2026-12-30T03:14:45.185891Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:45.186741Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai_137.py::test_summary_route_refusals_and_one_at_a_time 2026-12-30T03:14:45.812413Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:45.813284Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:45.917147Z [info     ] Audit                          action=ai_summary_pdf detail='conversation=2 server=s1 llm=m charts=0 lang=ja' ip=testclient user=localadmin
2026-12-30T03:14:46.425342Z [warning  ] AI summary PDF failed          conversation=2 error='stop here'
PASSED
tests/test_ai_137.py::test_summary_says_what_it_is_doing PASSED
tests/test_ai_137.py::test_no_remaining_time_guess_for_an_ai_summary PASSED
tests/test_ai_137.py::test_marked_key_facts_are_the_only_markup PASSED
tests/test_ai_137.py::test_time_buckets_without_data_are_filled PASSED
tests/test_ai_137.py::test_pictures_are_found_with_their_headings PASSED
tests/test_ai_137.py::test_timeline_svg_escapes_and_draws PASSED
tests/test_ai_137.py::test_summary_specs_put_pictures_after_charts_and_keep_them_out_of_the_query_appendix PASSED
tests/test_ai_137.py::test_model_times_become_short_local_times PASSED
tests/test_ai_137.py::test_pictures_are_drawn_offline PASSED
tests/test_ai_137.py::test_summary_look_is_validated PASSED
tests/test_ai_137.py::test_summary_look_saves_and_is_the_default 2026-12-30T03:14:54.165263Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:54.166400Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:54.217436Z [info     ] Audit                          action=ai_settings_saved detail='chat=True analysis=False mcp=False default=l llm[l]=openai:http://10.0.0.5:8080/v1:m:external=False' ip=testclient user=localadmin
PASSED
tests/test_ai_137.py::test_report_history_keeps_the_title 2026-12-30T03:14:54.804187Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:54.804938Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai_137.py::test_cover_names_the_model_and_the_server_software PASSED
tests/test_ai_137.py::test_a_lone_count_takes_the_whole_row PASSED
tests/test_ai_137.py::test_conversation_becomes_a_case_with_its_timeline 2026-12-30T03:14:55.379555Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:14:55.380440Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:14:55.425665Z [info     ] Audit                          action=ai_conversation_to_case detail='conversation=1 case=1 title=SSH 暴力破解 items=conversation:1,html:1,logs:1,manifest:1,queries:1' ip=testclient user=localadmin
PASSED
tests/test_ai_137.py::test_every_summary_progress_message_is_translated PASSED
tests/test_ai_137.py::test_system_prompt_warns_about_case_and_state_fields PASSED
tests/test_ai_137.py::test_the_query_appendix_counts_the_lines_of_a_message_list PASSED
tests/test_ai_137.py::test_a_broken_diagram_says_so_instead_of_mermaids_error_picture PASSED
tests/test_ai_137.py::test_the_usual_model_mistakes_are_repaired_and_drawn PASSED
tests/test_ai_137.py::test_a_long_label_wraps_under_display_scaling PASSED
tests/test_ai_137.py::test_a_subgraph_title_stays_on_one_line_inside_its_frame PASSED
tests/test_ai_137.py::test_a_chinese_summary_is_told_to_write_taiwan_usage PASSED
tests/test_ai_alert.py::test_the_definition_counts_the_search_over_the_window PASSED
tests/test_ai_alert.py::test_bad_values_are_refused_with_the_reason[kw0-title] PASSED
tests/test_ai_alert.py::test_bad_values_are_refused_with_the_reason[kw1-> or >=] PASSED
tests/test_ai_alert.py::test_bad_values_are_refused_with_the_reason[kw2-whole numbers] PASSED
tests/test_ai_alert.py::test_bad_values_are_refused_with_the_reason[kw3-threshold] PASSED
tests/test_ai_alert.py::test_bad_values_are_refused_with_the_reason[kw4-time range] PASSED
tests/test_ai_alert.py::test_bad_values_are_refused_with_the_reason[kw5-interval] PASSED
tests/test_ai_alert.py::test_bad_values_are_refused_with_the_reason[kw6-field name] PASSED
tests/test_ai_alert.py::test_create_wraps_first_then_tries_flat_once PASSED
tests/test_ai_alert.py::test_options_list_the_searches_once_and_ask_for_a_graylog_sign_in 2026-12-30T03:15:51.176958Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:15:51.178019Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ai_alert.py::test_create_checks_then_creates_as_the_user_and_audits 2026-12-30T03:15:52.236136Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:15:52.237927Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:15:52.328685Z [info     ] Audit                          action=ai_graylog_alert_created detail='message=2 server=s1 graylog_user=gl-user definition=cccccccccccccccccccccccc enabled=True condition=count>20 window=5m every=5m group_by=source_ip notifications=0 title=SSH spray' ip=testclient user=localadmin
2026-12-30T03:15:52.343883Z [info     ] Graylog alert from an AI answer failed error='Graylog refused the alert (HTTP 403): no permission' server=s1
2026-12-30T03:15:52.344392Z [warning  ] Audit                          action=ai_graylog_alert_failed detail='message=2 server=s1 graylog_user=gl-user error=Graylog refused the alert (HTTP 403): no permission' ip=testclient user=localadmin
PASSED
tests/test_ai_alert.py::test_ai_only_logins_cannot_reach_it PASSED
tests/test_ai_alert.py::test_a_search_run_several_times_is_one_choice_with_every_field_it_was_grouped_by PASSED
tests/test_ai_compact.py::test_off_by_default PASSED
tests/test_ai_compact.py::test_a_chat_that_fits_is_left_alone PASSED
tests/test_ai_compact.py::test_a_long_chat_keeps_the_newest_turns_and_summarises_the_rest 2026-12-30T03:15:52.401270Z [info     ] Earlier part of a chat summarised messages=20 parts=1 tokens=10
PASSED
tests/test_ai_compact.py::test_a_later_summary_starts_from_the_stored_one 2026-12-30T03:15:52.435404Z [info     ] Earlier part of a chat summarised messages=16 parts=1 tokens=10
PASSED
tests/test_ai_compact.py::test_figures_the_conversation_does_not_have_are_dropped 2026-12-30T03:15:52.468861Z [info     ] A line of a chat summary was left out: its figures are not in the conversation
2026-12-30T03:15:52.469176Z [info     ] A line of a chat summary was left out: its figures are not in the conversation
2026-12-30T03:15:52.469557Z [info     ] Earlier part of a chat summarised messages=20 parts=1 tokens=12
PASSED
tests/test_ai_compact.py::test_any_failure_answers_as_without_it[reply0] 2026-12-30T03:15:52.490906Z [warning  ] The earlier part of a chat could not be summarised; answered without it error='server down'
PASSED
tests/test_ai_compact.py::test_any_failure_answers_as_without_it[] 2026-12-30T03:15:52.527969Z [warning  ] The earlier part of a chat could not be summarised; answered without it error='the model wrote no usable summary'
PASSED
tests/test_ai_compact.py::test_any_failure_answers_as_without_it[ok] 2026-12-30T03:15:52.561832Z [warning  ] The earlier part of a chat could not be summarised; answered without it error='the model wrote no usable summary'
PASSED
tests/test_ai_compact.py::test_a_spent_token_limit_makes_no_summary PASSED
tests/test_ai_compact.py::test_stop_goes_through PASSED
tests/test_ai_compact.py::test_jt_ipam_data_does_not_reach_a_server_that_may_not_have_it 2026-12-30T03:15:52.621728Z [info     ] Earlier part of a chat summarised messages=20 parts=1 tokens=10
PASSED
tests/test_ai_compact.py::test_a_very_long_chat_takes_a_bounded_number_of_requests 2026-12-30T03:15:53.133626Z [info     ] Earlier part of a chat summarised messages=798 parts=4 tokens=11
PASSED
tests/test_ai_compact.py::test_one_huge_message_is_cut 2026-12-30T03:15:53.797877Z [info     ] Earlier part of a chat summarised messages=4 parts=1 tokens=10
PASSED
tests/test_ai_compact.py::test_the_summary_is_stored_with_the_conversation_and_old_databases_get_the_columns PASSED
tests/test_ai_compact.py::test_run_chat_sends_the_summary_and_counts_its_tokens 2026-12-30T03:15:54.187001Z [info     ] Earlier part of a chat summarised messages=30 parts=1 tokens=8
PASSED
tests/test_ai_compact.py::test_a_small_context_still_searches_for_a_follow_up PASSED
tests/test_ai_compact.py::test_the_newest_pair_is_kept_whatever_the_room PASSED
tests/test_ai_false_positive.py::test_incidents_the_answer_names_and_the_other_addresses PASSED
tests/test_ai_false_positive.py::test_addresses_skip_what_no_detector_reports PASSED
tests/test_ai_false_positive.py::test_route_lists_only_the_owners_answer_and_the_suppression_closes_the_incident 2026-12-30T03:15:55.108793Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:15:55.109996Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:15:55.223136Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=s1 detector=waf_scanner entity=10.9.1.5 days=30 condition=- reason=False positive per AI chat: WAF noise' ip=testclient user=localadmin
2026-12-30T03:15:55.224810Z [info     ] Audit                          action=security_incident_status detail='incident=1 status=closed (suppressed)' ip=testclient user=localadmin
PASSED
tests/test_ai_false_positive.py::test_ai_only_logins_cannot_reach_it PASSED
tests/test_ai_false_positive.py::test_the_page_offers_it_to_full_logins_and_sends_each_pick PASSED
tests/test_ai_field_types.py::test_a_number_only_metric_on_a_text_field_is_left_out_not_sent PASSED
tests/test_ai_field_types.py::test_every_metric_on_text_fields_falls_back_to_a_count PASSED
tests/test_ai_field_types.py::test_number_and_date_fields_are_untouched_and_dates_read_as_times PASSED
tests/test_ai_field_types.py::test_unknown_field_types_change_nothing PASSED
tests/test_ai_field_types.py::test_server_limits_reads_text_and_date_fields PASSED
tests/test_ai_field_types.py::test_a_refusal_the_type_list_missed_drops_that_metric_and_asks_again PASSED
tests/test_ai_field_types.py::test_other_graylog_errors_are_not_swallowed 2026-12-30T03:15:55.483310Z [info     ] AI tool failed                 channel=chat error='Graylog HTTP 500: boom' tool=aggregate
PASSED
tests/test_ai_followup.py::test_blocklist_leaves_own_and_internal_networks_out PASSED
tests/test_ai_followup.py::test_blocklist_formats[fortigate] PASSED
tests/test_ai_followup.py::test_blocklist_formats[pfsense] PASSED
tests/test_ai_followup.py::test_blocklist_formats[plain] PASSED
tests/test_ai_followup.py::test_blocklist_formats[csv] PASSED
tests/test_ai_followup.py::test_compare_shifts_both_ends_and_names_new_ones PASSED
tests/test_ai_followup.py::test_compare_says_when_graylog_held_nothing_then PASSED
tests/test_ai_followup.py::test_saved_search_needs_a_title_and_keeps_the_query PASSED
tests/test_ai_followup.py::test_message_to_colleagues_is_text_without_tables PASSED
tests/test_ai_followup.py::test_handover_reads_only_the_users_own_shift PASSED
tests/test_ai_followup.py::test_handover_keeps_every_question_within_its_room PASSED
tests/test_ai_followup.py::test_handover_drops_figures_the_conversations_do_not_hold 2026-12-30T03:15:55.789674Z [info     ] A line of a chat summary was left out: its figures are not in the conversation
PASSED
tests/test_ai_followup.py::test_a_cut_off_handover_is_not_stored PASSED
tests/test_ai_followup.py::test_blocklist_route_takes_only_values_of_the_answer 2026-12-30T03:15:56.379905Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_blocklist_route_takes_onl0/config.yaml database=/dev/shm/jtp/full/test_blocklist_route_takes_onl0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:15:56.381456Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:15:56.381986Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:15:56.382571Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:15:56.383625Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:15:56.384241Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:15:56.384811Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:15:56.390342Z [info     ] Scheduler started
2026-12-30T03:15:56.390739Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:15:56.491591Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:15:56.498519Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:15:56.596916Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:15:56.713991Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:15:56.940122Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:15:56.941227Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:15:56.987810Z [info     ] Audit                          action=ai_blocklist_exported detail='message=2 format=plain items=1 values=45.33.32.30' ip=testclient user=localadmin
PASSED2026-12-30T03:15:57.044570Z [info     ] API Audit listener stopped
2026-12-30T03:15:57.049216Z [info     ] Scheduler stopped

tests/test_ai_followup.py::test_another_users_answer_is_not_there 2026-12-30T03:15:57.512135Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_another_users_answer_is_n0/config.yaml database=/dev/shm/jtp/full/test_another_users_answer_is_n0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:15:57.514111Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:15:57.514755Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:15:57.515235Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:15:57.516062Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:15:57.516822Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:15:57.517495Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:15:57.521875Z [info     ] Scheduler started
2026-12-30T03:15:57.522356Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:15:57.644797Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:15:57.652308Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:15:57.769229Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:15:57.875254Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:15:58.108711Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:15:58.109715Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED2026-12-30T03:15:58.210929Z [info     ] API Audit listener stopped
2026-12-30T03:15:58.215518Z [info     ] Scheduler stopped

tests/test_ai_followup.py::test_share_goes_to_the_picked_channels_only 2026-12-30T03:15:58.739838Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_share_goes_to_the_picked_0/config.yaml database=/dev/shm/jtp/full/test_share_goes_to_the_picked_0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:15:58.741811Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:15:58.742612Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:15:58.743152Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:15:58.743935Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:15:58.744805Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:15:58.745742Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:15:58.750691Z [info     ] Scheduler started
2026-12-30T03:15:58.751290Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:15:58.856580Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:15:58.861742Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:15:58.965883Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:15:59.073613Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:15:59.273994Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:15:59.274958Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:15:59.319199Z [info     ] Audit                          action=ai_answer_shared detail='message=2 conversation=1 sent=zulip failed=-' ip=testclient user=localadmin
PASSED2026-12-30T03:15:59.324306Z [info     ] API Audit listener stopped
2026-12-30T03:15:59.328353Z [info     ] Scheduler stopped

tests/test_ai_followup.py::test_code_marks_are_not_sent_as_text PASSED
tests/test_ai_followup.py::test_a_search_needs_the_users_own_graylog_session 2026-12-30T03:16:00.241216Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_a_search_needs_the_users_0/config.yaml database=/dev/shm/jtp/full/test_a_search_needs_the_users_0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:16:00.242802Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:16:00.243341Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:16:00.243966Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:16:00.244812Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:16:00.245556Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:16:00.246968Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:16:00.251730Z [info     ] Scheduler started
2026-12-30T03:16:00.252334Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:16:00.354471Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:16:00.358839Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:16:00.472217Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:16:00.584193Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:16:00.870233Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:00.871469Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED2026-12-30T03:16:00.932179Z [info     ] API Audit listener stopped
2026-12-30T03:16:00.940224Z [info     ] Scheduler stopped

tests/test_ai_followup.py::test_handover_becomes_a_conversation 2026-12-30T03:16:01.417401Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_handover_becomes_a_conver0/config.yaml database=/dev/shm/jtp/full/test_handover_becomes_a_conver0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:16:01.419085Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:16:01.419657Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:16:01.420109Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:16:01.420652Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:16:01.421200Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:16:01.421645Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:16:01.425075Z [info     ] Scheduler started
2026-12-30T03:16:01.425532Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:16:01.517460Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:16:01.522462Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:16:01.624620Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:16:01.711609Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:16:01.974664Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:01.975753Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:16:02.139973Z [info     ] Audit                          action=ai_handover detail='hours=8 conversations=1 llm=local' ip=testclient user=localadmin
PASSED2026-12-30T03:16:02.274740Z [info     ] API Audit listener stopped
2026-12-30T03:16:02.279096Z [info     ] Scheduler stopped

tests/test_ai_followup.py::test_jt_ipam_answers_stay_out_of_an_external_llm 2026-12-30T03:16:02.835317Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_jt_ipam_answers_stay_out_0/config.yaml database=/dev/shm/jtp/full/test_jt_ipam_answers_stay_out_0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:16:02.836893Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:16:02.839962Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:16:02.841337Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:16:02.842307Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:16:02.843645Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:16:02.844398Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:16:02.850481Z [info     ] Scheduler started
2026-12-30T03:16:02.851132Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:16:02.958910Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:16:02.964098Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:16:03.090799Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:16:03.183654Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:16:03.390985Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:03.392455Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:16:03.417457Z [info     ] Audit                          action=ai_handover detail='hours=8 conversations=1 llm=local' ip=testclient user=localadmin
PASSED2026-12-30T03:16:03.436041Z [info     ] API Audit listener stopped
2026-12-30T03:16:03.440061Z [info     ] Scheduler stopped

tests/test_ai_graph_layout.py::test_no_connection_runs_behind_a_card_and_no_number_is_covered[skip-a-column] PASSED
tests/test_ai_graph_layout.py::test_no_connection_runs_behind_a_card_and_no_number_is_covered[dense] PASSED
tests/test_ai_graphs.py::test_process_tree_joins_by_guid_folds_repeats_and_marks_patterns PASSED
tests/test_ai_graphs.py::test_process_tree_without_guids_joins_by_host_and_pid PASSED
tests/test_ai_graphs.py::test_network_graph_counts_ports_blocked_and_numbers_by_first_seen PASSED
tests/test_ai_graphs.py::test_the_best_connection_fields_are_picked_from_data PASSED
tests/test_ai_graphs.py::test_the_graph_is_kept_with_the_step_and_the_model_is_told_not_to_redraw PASSED
tests/test_ai_graphs.py::test_the_page_draws_into_its_canvas_and_links_each_node PASSED
tests/test_ai_graphs.py::test_a_mermaid_label_starting_with_a_list_marker_is_drawn_as_written PASSED
tests/test_ai_graphs.py::test_a_mermaid_label_with_an_address_or_url_is_drawn_as_written PASSED
tests/test_ai_graphs.py::test_a_lone_process_under_an_unrecorded_parent_is_not_drawn PASSED
tests/test_ai_graphs.py::test_no_connections_draws_nothing_and_says_so PASSED
tests/test_ai_graphs.py::test_a_too_wide_flowchart_is_drawn_the_other_way_in_the_preview PASSED
tests/test_ai_graphs.py::test_the_graph_follows_the_chain_from_the_address_asked_about PASSED
tests/test_ai_limits.py::test_a_graylog_over_the_field_limit_gets_message_scoped_words_from_the_start PASSED
tests/test_ai_limits.py::test_field_scoped_queries_and_everything_are_left_alone PASSED
tests/test_ai_limits.py::test_a_small_graylog_keeps_bare_words_searching_every_field PASSED
tests/test_ai_limits.py::test_the_field_list_is_read_once_per_server PASSED
tests/test_ai_limits.py::test_a_refusal_the_field_list_did_not_predict_is_retried_scoped_and_remembered 2026-12-30T03:16:12.334510Z [info     ] Data Node list not readable    error='Graylog HTTP 403: forbidden'
2026-12-30T03:16:12.334788Z [info     ] Graylog field list not readable; bare words left as they are error='Graylog HTTP 403: forbidden' server=http://127.0.0.1:1
2026-12-30T03:16:12.334956Z [info     ] Graylog field types not readable; message and full_message treated as full text error='Graylog HTTP 403: forbidden' server=http://127.0.0.1:1
PASSED
tests/test_ai_limits.py::test_a_failed_call_records_the_query_it_really_sent 2026-12-30T03:16:12.412968Z [info     ] AI tool failed                 channel=chat error='Graylog HTTP 500: something else' tool=count_messages
PASSED
tests/test_ai_limits.py::test_the_link_of_a_rewritten_call_opens_the_same_search PASSED
tests/test_ai_limits.py::test_the_model_is_told_the_limits_before_its_first_call PASSED
tests/test_ai_limits.py::test_run_chat_puts_the_limits_in_the_system_prompt PASSED
tests/test_ai_limits.py::test_grouping_by_message_alone_gives_message_patterns_instead_of_a_refusal PASSED
tests/test_ai_limits.py::test_a_full_text_field_among_others_is_left_out_and_said_so PASSED
tests/test_ai_limits.py::test_the_site_field_types_decide_not_a_fixed_list PASSED
tests/test_ai_limits.py::test_unreadable_field_types_still_keep_message_out_of_a_grouping 2026-12-30T03:16:12.835049Z [info     ] Graylog field types not readable; message and full_message treated as full text error='Graylog HTTP 403: forbidden' server=http://127.0.0.1:1
PASSED
tests/test_ai_limits.py::test_top_values_of_message_gives_patterns PASSED
tests/test_ai_limits.py::test_the_model_is_told_which_fields_cannot_be_grouped PASSED
tests/test_ai_limits.py::test_a_message_reading_tool_over_its_hours_reads_the_last_hours_instead_of_failing PASSED
tests/test_ai_limits.py::test_a_narrowed_range_ending_at_a_fixed_time_keeps_its_end PASSED
tests/test_ai_limits.py::test_the_record_and_link_of_a_narrowed_call_show_the_range_that_ran PASSED
tests/test_ai_only_access.py::test_who_may_sign_in_for_ai_chat_only PASSED
tests/test_ai_only_access.py::test_which_apis_an_ai_chat_only_login_may_call PASSED
tests/test_ai_only_access.py::test_a_listed_role_signs_in_to_ai_chat_and_nothing_else 2026-12-30T03:16:13.744348Z [info     ] Audit                          action=login_success detail='User: alice @ s1 (AI chat only)' ip=testclient user=alice
PASSED
tests/test_ai_only_access.py::test_an_unlisted_role_is_still_refused 2026-12-30T03:16:15.296839Z [warning  ] Audit                          action=login_failed detail='User: alice @ s1: no allowed role; roles=Viewer' ip=testclient user=-
2026-12-30T03:16:15.297911Z [warning  ] Graylog login refused: no role allowed to use jt-glogarch allowed=['Admin'] reason='no allowed role' roles=['Viewer'] server=s1 user=alice
PASSED
tests/test_ai_only_access.py::test_the_account_check_says_what_an_account_may_read PASSED
tests/test_ai_only_access.py::test_an_administrator_checks_what_an_account_gets_here PASSED
tests/test_ai_only_access.py::test_an_ai_chat_only_login_downloads_only_its_own_summary_pdf 2026-12-30T03:16:15.952043Z [info     ] Audit                          action=login_success detail='User: alice @ s1 (AI chat only)' ip=testclient user=alice
2026-12-30T03:16:15.982539Z [info     ] Audit                          action=report_downloaded detail='report=ai-summary file=mine.pdf' ip=testclient user=alice
PASSED
tests/test_ai_only_access.py::test_the_page_hides_what_this_login_may_not_use PASSED
tests/test_ai_only_access.py::test_the_chat_drops_local_data_tools_for_an_ai_chat_only_login PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[*error*-starts with] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[not source:mail-upper case] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[source:$host$-Enterprise] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[source:(mail mg1)-operator inside] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[source:*mail-starts with] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[source:/.*mail.*/i-no flags] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[source:mail AND not user_name:root-upper case] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[source:mg1 and source:mail2-upper case] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[source:mg1 or source:mail2-upper case] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[source_ip:192.0.2.0/24-CIDR] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[user_name:$u$ AND source:mail-Enterprise] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[user_name:(root jason)-operator inside] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[user_name:*ROOT*-starts with] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[user_name:/ROOT/i-no flags] PASSED
tests/test_ai_query_syntax.py::test_measured_wrong_forms_are_refused_with_the_fix[user_name:root OR NOT source:mail-OR NOT] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[*] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[*:*] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[  ] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:mail] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:"mail"] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:mail*] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:mail.jason.tools] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:/mail.*/] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[message:/fail.*/] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[user_name:roo?] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:(mail OR mg1)] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[user_name:(root OR jason)] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:mail OR source:mg1] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:mail AND NOT user_name:root] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:mail -user_name:root] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[user_name:root OR (*:* AND NOT source:mail)] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[_exists_:user_name] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[NOT _exists_:user_name] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[user_name:*] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[http_response_code:[400 TO 499]] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[http_response_code:>=400] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[http_response_code:{200 TO 403]] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source_ip:"192.0.2.68"] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source_ip:192.0.2.*] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source_ip:"10.0.0.0/8"] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[message:"session opened"] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[message:"session opened"~3] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[source:mail~] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[message:"could not and should not"] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[message:"a/b/i"] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[resource:\\/posts\\/45326] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[event_category:authentication AND event_outcome:failure] PASSED
tests/test_ai_query_syntax.py::test_measured_right_forms_pass[user_name:/.*[$]/] PASSED
tests/test_ai_query_syntax.py::test_the_prompt_carries_the_rules_and_the_open_enterprise_difference PASSED
tests/test_ai_query_syntax.py::test_call_tool_refuses_before_graylog_is_asked PASSED
tests/test_ai_review_140.py::test_ipam_answers_are_withheld_only_where_they_may_not_go PASSED
tests/test_ai_review_140.py::test_a_conversation_read_back_from_the_database_is_withheld_too PASSED
tests/test_ai_review_140.py::test_the_summary_withholds_them_too_and_keeps_them_when_allowed 2026-12-30T03:16:16.487002Z [warning  ] Summary text failed; the report keeps the charts error=offline
2026-12-30T03:16:16.495454Z [warning  ] Summary text failed; the report keeps the charts error=offline
PASSED
tests/test_ai_review_140.py::test_figures_found_in_the_results_pass PASSED
tests/test_ai_review_140.py::test_an_unchecked_scheduled_answer_sends_only_the_problem_notice 2026-12-30T03:16:16.519625Z [info     ] Scheduled question started     conversation=<MagicMock name='mock.ai_create_conversation()' id='140702074328192'> schedule=daily source=scheduled
2026-12-30T03:16:16.520254Z [warning  ] Scheduled question answer not checked conversation=<MagicMock name='mock.ai_create_conversation()' id='140702074328192'> problems='The answer was written without querying Graylog' schedule=daily
PASSED
tests/test_ai_review_140.py::test_a_checked_scheduled_answer_is_a_result 2026-12-30T03:16:16.545597Z [info     ] Scheduled question started     conversation=<MagicMock name='mock.ai_create_conversation()' id='140702077815872'> schedule=daily source=scheduled
2026-12-30T03:16:16.546121Z [info     ] Scheduled question finished    conversation=<MagicMock name='mock.ai_create_conversation()' id='140702077815872'> mailed=0 notified=1 pdf=None schedule=daily
PASSED
tests/test_ai_review_140.py::test_a_missing_llm_stops_and_is_reported_even_with_notification_off 2026-12-30T03:16:16.558483Z [warning  ] Scheduled question failed      error='LLM server retired is no longer configured' schedule=daily
PASSED
tests/test_ai_review_140.py::test_summary_over_streams_says_all_only_when_every_stream_was_read PASSED
tests/test_ai_review_140.py::test_figures_from_what_the_calls_asked_are_not_unmatched PASSED
tests/test_ai_review_140.py::test_figure_check_reads_short_dates_and_percentages_as_what_they_are PASSED
tests/test_ai_scheduled.py::test_the_cron_must_fire_and_at_most_hourly[0 8 * * 1-] PASSED
tests/test_ai_scheduled.py::test_the_cron_must_fire_and_at_most_hourly[30 7 * * 1-5-] PASSED
tests/test_ai_scheduled.py::test_the_cron_must_fire_and_at_most_hourly[0 8 1 * *-] PASSED
tests/test_ai_scheduled.py::test_the_cron_must_fire_and_at_most_hourly[0 8 * *-five cron fields] PASSED
tests/test_ai_scheduled.py::test_the_cron_must_fire_and_at_most_hourly[0 25 * * *-not a valid cron] PASSED
tests/test_ai_scheduled.py::test_the_cron_must_fire_and_at_most_hourly[*/10 * * * *-once an hour] PASSED
tests/test_ai_scheduled.py::test_the_cron_must_fire_and_at_most_hourly[0 8 * * 8-not a valid cron] PASSED
tests/test_ai_scheduled.py::test_clean_checks_every_value PASSED
tests/test_ai_scheduled.py::test_the_notification_leaves_dashboards_out PASSED
tests/test_ai_scheduled.py::test_the_table_stores_lists_and_records_runs PASSED
tests/test_ai_scheduled.py::test_a_run_answers_as_the_server_and_stores_a_new_conversation 2026-12-30T03:16:16.801056Z [info     ] Scheduled question started     conversation=1 schedule='Weekly spray' source=scheduled
2026-12-30T03:16:16.803499Z [info     ] Scheduled question finished    conversation=1 mailed=1 notified=2 pdf=x.pdf schedule='Weekly spray'
PASSED
tests/test_ai_scheduled.py::test_a_failed_or_off_run_says_why 2026-12-30T03:16:16.871876Z [info     ] Scheduled question started     conversation=1 schedule=n source=scheduled
2026-12-30T03:16:16.872233Z [warning  ] Scheduled question failed      error='LLM unreachable' schedule=n
PASSED
tests/test_ai_scheduled.py::test_the_scheduler_registers_only_what_should_run 2026-12-30T03:16:16.932590Z [info     ] Scheduled AI question registered cron='0 8 * * 1' schedule=a
PASSED
tests/test_ai_scheduled.py::test_routes_save_list_run_and_delete 2026-12-30T03:16:17.547904Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:17.548972Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:16:17.603847Z [info     ] Audit                          action=ai_schedule_saved detail='id=1 created name=Weekly spray server=s1 cron=0 8 * * 1 pdf=1 recipients=1 notify=0 enabled=1 question=q' ip=testclient user=localadmin
2026-12-30T03:16:17.645271Z [info     ] Audit                          action=ai_schedule_saved detail='id=1 changed name=Renamed server=s1 cron=0 8 * * 1 pdf=1 recipients=1 notify=0 enabled=1 question=q' ip=testclient user=localadmin
2026-12-30T03:16:17.703655Z [info     ] Audit                          action=ai_schedule_run detail='id=1 name=Renamed' ip=testclient user=localadmin
2026-12-30T03:16:17.750276Z [info     ] Audit                          action=ai_schedule_deleted detail='id=1 name=Renamed' ip=testclient user=localadmin
PASSED
tests/test_ai_scheduled.py::test_ai_only_logins_cannot_reach_it PASSED
tests/test_ai_table_markdown.py::test_a_table_copies_as_markdown PASSED
tests/test_ai_table_markdown.py::test_a_table_still_copies_for_a_spreadsheet PASSED
tests/test_ai_table_markdown.py::test_a_code_block_has_one_copy_button_and_a_table_two PASSED
tests/test_ai_table_markdown.py::test_every_language_has_the_label PASSED
tests/test_ai_zero_hint.py::test_a_state_word_in_the_message_text_is_found_as_a_field_value PASSED
tests/test_ai_zero_hint.py::test_a_keyword_value_in_the_wrong_case_gets_the_real_value PASSED
tests/test_ai_zero_hint.py::test_a_field_name_that_does_not_exist_gets_similar_names PASSED
tests/test_ai_zero_hint.py::test_a_value_the_field_never_holds_lists_what_it_does_hold PASSED
tests/test_ai_zero_hint.py::test_part_of_a_keyword_value_names_the_whole_values PASSED
tests/test_ai_zero_hint.py::test_a_mixed_case_bare_word_is_found_in_the_messages PASSED
tests/test_ai_zero_hint.py::test_an_innocent_condition_is_not_blamed PASSED
tests/test_ai_zero_hint.py::test_a_field_with_no_value_names_the_fields_the_messages_have PASSED
tests/test_ai_zero_hint.py::test_probes_are_capped PASSED
tests/test_ai_zero_hint.py::test_rest_of_query_and_clause_parsing PASSED
tests/test_ai_zero_hint.py::test_for_result_only_runs_on_an_empty_result PASSED
tests/test_ai_zero_hint.py::test_call_tool_adds_the_hints PASSED
tests/test_ai_zero_hint.py::test_the_prompt_points_at_the_hints PASSED
tests/test_ai_zero_hint.py::test_find_fields_shows_the_real_values_of_a_state_field PASSED
tests/test_ai_zero_hint.py::test_find_fields_finds_a_rare_value_the_sample_missed PASSED
tests/test_ai_zero_hint.py::test_find_fields_locates_part_of_a_value_and_text PASSED
tests/test_ai_zero_hint.py::test_find_fields_on_nothing_says_so PASSED
tests/test_ai_zero_hint.py::test_find_fields_stays_within_its_probe_budget PASSED
tests/test_ai_zero_hint.py::test_profile_and_state_like PASSED
tests/test_ai_zero_hint.py::test_several_wrong_conditions_still_get_hints PASSED
tests/test_ai_zero_hint.py::test_find_fields_is_a_core_tool_and_in_the_prompt PASSED
tests/test_ai_zero_hint.py::test_a_condition_is_not_added_to_itself PASSED
tests/test_alerting.py::test_schedule_value_is_the_current_state PASSED
tests/test_alerting.py::test_add_remove_replace_keep_other_entries_untouched PASSED
tests/test_alerting.py::test_action_validation PASSED
tests/test_alerting.py::test_plan_splits_change_unchanged_skipped PASSED
tests/test_alerting.py::test_title_tags PASSED
tests/test_alerting.py::test_disabled_definitions_stay_disabled PASSED
tests/test_alerting.py::test_a_definition_edited_after_the_preview_is_not_overwritten PASSED
tests/test_alerting.py::test_other_fields_edited_meanwhile_are_kept PASSED
tests/test_alerting.py::test_one_failure_does_not_stop_the_rest_and_is_logged 2026-12-30T03:16:21.250113Z [warning  ] Alerting change failed         definition=b error='Graylog HTTP 500: boom'
PASSED
tests/test_alerting.py::test_expired_signin_stops_the_batch PASSED
tests/test_alerting.py::test_cancel_stops_between_definitions PASSED
tests/test_alerting.py::test_graylog_storing_a_different_state_is_a_failure_not_a_success 2026-12-30T03:16:21.430057Z [warning  ] Graylog changed an event definition's state; putting it back definition=off now=ENABLED was=DISABLED
2026-12-30T03:16:21.430924Z [warning  ] Alerting change failed         definition=off error='Graylog stored something else: state changed DISABLED -> ENABLED'
PASSED
tests/test_alerting.py::test_undo_restores_and_skips_what_was_changed_since PASSED
tests/test_alerting.py::test_a_change_sent_but_never_confirmed_can_still_be_undone PASSED
tests/test_alerting.py::test_client_sends_schedule_matching_state_and_the_whole_body PASSED
tests/test_alerting.py::test_client_maps_401_and_403 PASSED
tests/test_alerting.py::test_paging_reads_every_definition PASSED
tests/test_alerting.py::test_identity_secret_never_goes_into_the_cookie_session PASSED
tests/test_alerting.py::test_expired_identity_is_not_used PASSED
tests/test_alerting.py::test_valid_until_parsing PASSED
tests/test_alerting.py::test_login_keeps_a_graylog_session_not_the_password PASSED
tests/test_alerting.py::test_token_login_keeps_the_token 2026-12-30T03:16:21.617421Z [info     ] No Graylog session for this login (token login, or sessions unavailable) error=no server=log4
PASSED
tests/test_alerting.py::test_no_graylog_identity_asks_to_sign_in_with_403_not_401 PASSED
tests/test_alerting.py::test_preview_then_apply_runs_exactly_the_previewed_plan 2026-12-30T03:16:22.005430Z [info     ] Audit                          action=alerting_apply detail='add Zulip on 2 event definition(s) @ log4 as Graylog user alice (job 5651c77d-d964-47ff-b4b8-2fbc19e692f5)' ip=testclient user=alice
PASSED
tests/test_alerting.py::test_a_plan_belongs_to_the_browser_session_that_made_it PASSED
tests/test_alerting.py::test_unknown_notification_is_refused PASSED
tests/test_alerting.py::test_undo_through_the_api 2026-12-30T03:16:22.611540Z [info     ] Audit                          action=alerting_apply detail='add Zulip on 2 event definition(s) @ log4 as Graylog user alice (job 4159eec2-0150-462f-a9be-88e96ea72fcd)' ip=testclient user=alice
2026-12-30T03:16:22.798322Z [info     ] Audit                          action=alerting_apply detail='undo batch 4159eec2 on 2 event definition(s) @ log4 as Graylog user alice (job 35c50773-fed3-4f31-89df-a99f81b50aa0)' ip=testclient user=alice
PASSED
tests/test_alerting.py::test_search_and_quick_filters_in_the_real_js PASSED
tests/test_alerting.py::test_logout_closes_the_graylog_session PASSED
tests/test_alerting.py::test_definition_detail_is_read_live_and_ids_are_checked PASSED
tests/test_alerting.py::test_web_url_from_api_url PASSED
tests/test_alerting.py::test_condition_and_duration_rendering_in_the_real_js PASSED
tests/test_alerting.py::test_a_state_flipped_by_graylog_is_put_back_once 2026-12-30T03:16:23.435287Z [warning  ] Graylog changed an event definition's state; putting it back definition=off now=ENABLED was=DISABLED
PASSED
tests/test_alerting.py::test_an_unknown_state_is_skipped_before_anything_is_written PASSED
tests/test_alerting.py::test_a_failed_row_can_be_undone PASSED
tests/test_alerting.py::test_the_page_offers_undo_for_failed_rows_and_the_routes_check_ids PASSED
tests/test_api_error_handling.py::test_index_sets_catches_401 PASSED
tests/test_api_error_handling.py::test_streams_catches_401 PASSED
tests/test_api_error_handling.py::test_index_sets_catches_connection_error PASSED
tests/test_api_error_handling.py::test_streams_catches_connection_error PASSED
tests/test_api_heap_hint.py::test_estimate_is_about_200_per_second_per_gb[1-200-True] PASSED
tests/test_api_heap_hint.py::test_estimate_is_about_200_per_second_per_gb[1.5-300-True] PASSED
tests/test_api_heap_hint.py::test_estimate_is_about_200_per_second_per_gb[3-600-True] PASSED
tests/test_api_heap_hint.py::test_estimate_is_about_200_per_second_per_gb[3.9-780-True] PASSED
tests/test_api_heap_hint.py::test_estimate_is_about_200_per_second_per_gb[4-800-False] PASSED
tests/test_api_heap_hint.py::test_estimate_is_about_200_per_second_per_gb[8-1600-False] PASSED
tests/test_api_heap_hint.py::test_unknown_heap_gives_no_estimate PASSED
tests/test_api_heap_hint.py::test_a_small_heap_is_reported_with_its_speed 2026-12-30T03:16:24.652967Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:24.654025Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_api_heap_hint.py::test_unknown_server_and_unreadable_graylog_show_nothing 2026-12-30T03:16:25.247963Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:25.248800Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_api_heap_hint.py::test_api_in_use_follows_the_default_mode_and_api_schedules 2026-12-30T03:16:25.906636Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:25.908300Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_api_heap_hint.py::test_dialogs_and_sizing_card_use_the_hint PASSED
tests/test_api_heap_hint.py::test_hint_text_in_every_language PASSED
tests/test_api_heap_hint.py::test_the_sizing_card_is_actually_shown PASSED
tests/test_archive_alerts.py::test_disk_blocked_is_the_exporters_rule PASSED
tests/test_archive_alerts.py::test_receivers_need_a_channel_and_error_notifications PASSED
tests/test_archive_alerts.py::test_only_log_sets_that_delete_are_watched PASSED
tests/test_archive_alerts.py::test_up_to_date_archiving_shows_nothing PASSED
tests/test_archive_alerts.py::test_days_left_follow_the_index_that_holds_the_archive_end PASSED
tests/test_archive_alerts.py::test_the_set_with_the_shortest_retention_decides PASSED
tests/test_archive_alerts.py::test_logs_already_deleted_are_named_with_their_period PASSED
tests/test_archive_alerts.py::test_unreadable_ranges_or_no_archive_judge_nothing PASSED
tests/test_archive_alerts.py::test_route_reports_blocked_unheard_and_the_deletion_estimate 2026-12-30T03:16:26.788922Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:26.789791Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:16:26.887067Z [error    ] Insufficient disk space        available_mb=15963.5 required_mb=1000000000
2026-12-30T03:16:26.932238Z [error    ] Insufficient disk space        available_mb=15963.5 required_mb=1000000000
PASSED
tests/test_archive_alerts.py::test_route_is_quiet_when_all_is_well 2026-12-30T03:16:28.060691Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:28.061457Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_archive_alerts.py::test_the_banner_renders_in_the_page PASSED
tests/test_archive_day_coverage.py::test_empty PASSED
tests/test_archive_day_coverage.py::test_counts_days_that_hold_an_archive_not_the_span PASSED
tests/test_archive_day_coverage.py::test_deleted_archives_do_not_count PASSED
tests/test_archive_day_coverage.py::test_an_archive_longer_than_a_day_covers_the_days_in_between PASSED
tests/test_archive_day_coverage.py::test_end_time_is_exclusive PASSED
tests/test_archive_day_coverage.py::test_gap_list_is_capped PASSED
tests/test_archive_ids_endpoint.py::test_ids_endpoint_scoped_to_time_filter 2026-12-30T03:16:41.773996Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:41.774850Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_archive_ids_endpoint.py::test_ids_endpoint_scoped_to_server_and_stream 2026-12-30T03:16:42.705422Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:42.706392Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_archive_ids_endpoint.py::test_ids_endpoint_status_completed_excludes_others 2026-12-30T03:16:43.660061Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:43.661119Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_archive_ids_endpoint.py::test_ids_endpoint_requires_auth PASSED
tests/test_archive_ids_endpoint.py::test_capacity_estimate_sums_volume_and_reports_fit 2026-12-30T03:16:45.783431Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:45.787086Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_archive_ids_endpoint.py::test_capacity_estimate_requires_archive_ids 2026-12-30T03:16:46.490058Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:46.491148Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_archive_ids_endpoint.py::test_capacity_estimate_waits_for_credentials_without_an_error PASSED
tests/test_archive_index.py::test_what_the_index_keeps PASSED
tests/test_archive_index.py::test_the_packed_sets_come_back_the_same PASSED
tests/test_archive_index.py::test_reading_a_question PASSED
tests/test_archive_index.py::test_an_address_is_found_with_who_when_and_whether_it_was_allowed PASSED
tests/test_archive_index.py::test_networks_names_hashes_and_ipv6 PASSED
tests/test_archive_index.py::test_lists_count_only_what_this_site_contacted PASSED
tests/test_archive_index.py::test_what_was_not_read_is_said PASSED
tests/test_archive_index.py::test_a_hash_collision_is_not_reported PASSED
tests/test_archive_index.py::test_the_builder_indexes_forgets_and_reports 2026-12-30T03:16:48.195845Z [warning  ] Archive could not be indexed   archive=3 error='The archive file is missing'
PASSED
tests/test_archive_index.py::test_a_cut_archive_is_not_covered 2026-12-30T03:16:50.978116Z [warning  ] Archive could not be indexed   archive=1 error='The archive ended after 6 of 100 messages'
PASSED
tests/test_archive_index.py::test_the_builder_gives_way_to_archiving 2026-12-30T03:16:52.285486Z [warning  ] Archive index not extended: too little free disk space path=/dev/shm/jtp/full/test_the_builder_gives_way_to_0
PASSED
tests/test_archive_index.py::test_a_damaged_index_is_built_again 2026-12-30T03:16:53.532459Z [warning  ] The archive index is damaged and is built again error='file is not a database'
PASSED
tests/test_archive_index.py::test_the_automatic_one_makes_one_incident_per_host_once PASSED
tests/test_archive_index.py::test_only_the_newest_results_are_kept PASSED
tests/test_archive_index.py::test_the_briefing_tells_of_contacts_in_the_archives PASSED
tests/test_archive_index.py::test_the_api 2026-12-30T03:16:58.104846Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_the_api0/config.yaml database=/dev/shm/jtp/full/test_the_api0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:16:58.106750Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:16:58.107275Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:16:58.107870Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:16:58.108528Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:16:58.109117Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:16:58.109886Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:16:58.112926Z [info     ] Scheduler started
2026-12-30T03:16:58.113456Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:16:58.113776Z [info     ] API Audit disabled
2026-12-30T03:16:58.129293Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:16:58.251833Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:16:58.253711Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:16:58.395196Z [info     ] Audit                          action=security_lookback_settings detail='archive_index=True retro_auto=False' ip=testclient user=localadmin
2026-12-30T03:16:59.491262Z [info     ] Audit                          action=security_lookback detail='mode=values values=2' ip=testclient user=localadmin
2026-12-30T03:16:59.589371Z [info     ] Audit                          action=security_lookback_settings detail='archive_index=False' ip=testclient user=localadmin
2026-12-30T03:16:59.600642Z [info     ] Audit                          action=security_lookback_index_clear detail= ip=testclient user=localadmin
PASSED2026-12-30T03:16:59.620677Z [info     ] API Audit listener stopped
2026-12-30T03:16:59.621984Z [info     ] Scheduler stopped

tests/test_archive_status.py::test_gaps_merge_overlaps_and_skip_short_holes PASSED
tests/test_archive_status.py::test_status_reports_totals_gaps_problems_and_disk PASSED
tests/test_archive_status.py::test_gap_list_is_newest_first_and_capped PASSED
tests/test_archive_status.py::test_jobs_schedules_and_running_eta PASSED
tests/test_archive_status.py::test_empty_db PASSED
tests/test_archive_status.py::test_the_ai_tool_returns_it PASSED
tests/test_archive_status.py::test_eta_matches_the_old_rule PASSED
tests/test_archive_streaming.py::test_streaming_returns_all_messages_incl_tricky_content 2026-12-30T03:17:00.003413Z [info     ] Archive written                messages=1000 path=/dev/shm/jtp/full/test_streaming_returns_all_mes0/test/s1/2026/01/01/test_s1_20260101T000000Z_20260101T010000Z_001.json.gz size_mb=0.01
PASSED
tests/test_archive_streaming.py::test_empty_and_single 2026-12-30T03:17:00.072780Z [info     ] Archive written                messages=0 path=/dev/shm/jtp/full/test_empty_and_single0/test/s1/2026/01/01/test_s1_20260101T000000Z_20260101T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:17:00.075006Z [info     ] Archive written                messages=1 path=/dev/shm/jtp/full/test_empty_and_single0/b/test/s1/2026/01/01/test_s1_20260101T000000Z_20260101T010000Z_001.json.gz size_mb=0.00
PASSED
tests/test_archive_streaming.py::test_batching_shape 2026-12-30T03:17:00.083727Z [info     ] Archive written                messages=105 path=/dev/shm/jtp/full/test_batching_shape0/test/s1/2026/01/01/test_s1_20260101T000000Z_20260101T010000Z_001.json.gz size_mb=0.00
PASSED
tests/test_archive_streaming.py::test_memory_is_bounded_not_whole_file 2026-12-30T03:17:01.177844Z [info     ] Archive written                messages=20000 path=/dev/shm/jtp/full/test_memory_is_bounded_not_who0/test/s1/2026/01/01/test_s1_20260101T000000Z_20260101T010000Z_001.json.gz size_mb=0.12
PASSED
tests/test_archive_timeline_long_span.py::test_every_day_gets_a_bar_with_a_positive_width[30] PASSED
tests/test_archive_timeline_long_span.py::test_every_day_gets_a_bar_with_a_positive_width[365] PASSED
tests/test_archive_timeline_long_span.py::test_every_day_gets_a_bar_with_a_positive_width[2666] PASSED
tests/test_archive_timeline_long_span.py::test_every_day_gets_a_bar_with_a_positive_width[3091] PASSED
tests/test_archive_timeline_long_span.py::test_every_day_gets_a_bar_with_a_positive_width[4000] PASSED
tests/test_arrival.py::test_each_place_a_log_stops_has_its_own_answer PASSED
tests/test_arrival.py::test_a_stored_log_with_a_wrong_time_is_named[0-stored_ok] PASSED
tests/test_arrival.py::test_a_stored_log_with_a_wrong_time_is_named[-20-stored_ok] PASSED
tests/test_arrival.py::test_a_stored_log_with_a_wrong_time_is_named[28800-future_zone] PASSED
tests/test_arrival.py::test_a_stored_log_with_a_wrong_time_is_named[28799-future_zone] PASSED
tests/test_arrival.py::test_a_stored_log_with_a_wrong_time_is_named[-28800-past_zone] PASSED
tests/test_arrival.py::test_a_stored_log_with_a_wrong_time_is_named[19800-future_zone] PASSED
tests/test_arrival.py::test_a_stored_log_with_a_wrong_time_is_named[4000-future_clock] PASSED
tests/test_arrival.py::test_a_stored_log_with_a_wrong_time_is_named[-3456000-past_clock] PASSED
tests/test_arrival.py::test_the_late_value_is_read_only_where_there_is_no_codec_counter PASSED
tests/test_arrival.py::test_values_over_a_time_window_that_fall_are_not_new_failures PASSED
tests/test_arrival.py::test_a_stored_log_does_not_hide_a_lost_one PASSED
tests/test_arrival.py::test_an_input_that_refuses_logs_without_a_readable_time_says_so PASSED
tests/test_arrival.py::test_the_search_reaches_the_future_and_names_its_fields PASSED
tests/test_arrival.py::test_the_sender_must_be_an_address PASSED
tests/test_arrival.py::test_what_a_device_sends_is_recognised PASSED
tests/test_arrival.py::test_the_test_port_receives_both_ways_and_closes PASSED
tests/test_arrival.py::test_the_list_is_cleared_after_the_port_closed PASSED
tests/test_arrival.py::test_the_test_port_keeps_to_its_limits PASSED
tests/test_arrival.py::test_every_code_has_its_text_in_every_language PASSED
tests/test_arrival.py::test_the_panel_has_its_own_container PASSED
tests/test_arrival.py::test_a_step_that_failed_does_not_keep_its_success_label PASSED
tests/test_audit.py::test_decode_username_basic PASSED
tests/test_audit.py::test_decode_username_token PASSED
tests/test_audit.py::test_decode_username_session PASSED
tests/test_audit.py::test_decode_username_empty PASSED
tests/test_audit.py::test_classify_sensitive PASSED
tests/test_audit.py::test_classify_not_sensitive PASSED
tests/test_audit.py::test_classify_operation PASSED
tests/test_audit.py::test_parse_syslog_payload PASSED
tests/test_audit.py::test_parse_syslog_hostname PASSED
tests/test_audit.py::test_parse_nginx_json PASSED
tests/test_audit.py::test_process_raw_entry PASSED
tests/test_audit.py::test_process_raw_entry_no_auth PASSED
tests/test_audit.py::test_db_api_audit_insert_and_list PASSED
tests/test_audit.py::test_api_audit_config_default PASSED
tests/test_audit.py::test_api_audit_config_custom_retention PASSED
tests/test_audit.py::test_settings_has_op_audit PASSED
tests/test_audit.py::test_settings_op_audit_from_yaml PASSED
tests/test_audit.py::test_settings_op_audit_missing_retention PASSED
tests/test_audit.py::test_settings_no_op_audit_section PASSED
tests/test_audit.py::test_db_api_audit_stats_all_time PASSED
tests/test_audit.py::test_token_resolve PASSED
tests/test_audit.py::test_notify_event_sensitive PASSED
tests/test_audit.py::test_is_noise_prepare_preview PASSED
tests/test_audit.py::test_is_noise_non_api PASSED
tests/test_audit.py::test_is_noise_whitelisted PASSED
tests/test_audit.py::test_is_noise_unlisted PASSED
tests/test_audit.py::test_cleanup_uses_audit_retention 2026-12-30T03:17:12.047176Z [info     ] No archives to clean up        retention_days=1095
2026-12-30T03:17:12.069986Z [info     ] Cleaned audit records          deleted=1 retention_days=180
2026-12-30T03:17:12.070367Z [info     ] Cleanup completed              bytes_freed=0 files_deleted=0
2026-12-30T03:17:12.103089Z [info     ] No archives to clean up        retention_days=1095
2026-12-30T03:17:12.113007Z [info     ] Cleanup completed              bytes_freed=0 files_deleted=0
PASSED
tests/test_audit.py::test_cleanup_audit_no_config 2026-12-30T03:17:15.257412Z [info     ] No archives to clean up        retention_days=1095
2026-12-30T03:17:15.281518Z [info     ] Cleaned audit records          deleted=1 retention_days=180
2026-12-30T03:17:15.282021Z [info     ] Cleanup completed              bytes_freed=0 files_deleted=0
PASSED
tests/test_audit_coverage.py::test_every_state_changing_route_is_audited PASSED
tests/test_audit_coverage.py::test_destructive_routes_are_audited PASSED
tests/test_audit_coverage.py::test_the_allowlist_does_not_cover_a_route_that_no_longer_exists PASSED
tests/test_audit_coverage.py::test_allowlist_entries_state_a_reason PASSED
tests/test_audit_coverage.py::test_the_internal_audit_log_is_reachable_from_the_ui PASSED
tests/test_audit_coverage.py::test_graylog_stats_are_hidden_on_the_internal_tab PASSED
tests/test_audit_heartbeat.py::test_probe_failure_reason_is_kept_not_debug_dropped PASSED
tests/test_audit_heartbeat.py::test_alert_body_carries_the_reason PASSED
tests/test_audit_heartbeat.py::test_a_single_transient_failure_does_not_alert PASSED
tests/test_audit_heartbeat.py::test_a_successful_probe_clears_the_streak PASSED
tests/test_audit_heartbeat.py::test_streak_state_is_initialised PASSED
tests/test_audit_names.py::test_graylog7_create_bodies_give_their_title PASSED
tests/test_audit_names.py::test_a_body_cut_short_still_gives_its_title PASSED
tests/test_audit_names.py::test_the_id_is_matched_to_the_create_running_in_its_second PASSED
tests/test_audit_names.py::test_create_then_delete_between_refreshes_is_named PASSED
tests/test_audit_names.py::test_a_known_resource_keeps_its_cached_name PASSED
tests/test_audit_names.py::test_stored_rows_are_named_at_start 2026-12-30T03:18:43.786611Z [info     ] Named stored audit entries     count=2
PASSED
tests/test_audit_names.py::test_lists_are_read_past_the_first_page PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[POST-/api/users/local:admin/tokens/backup-tool-user.token_create] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[DELETE-/api/users/local:admin/tokens/aabbccddeeff001122334455-user.token_delete] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[POST-/api/users/admin/tokens/ci%20runner-user.token_create] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[POST-/api/users-user.create] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[PUT-/api/users/admin-user.modify] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[DELETE-/api/users/bob-user.delete] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[PUT-/api/users/admin/password-user.password_change] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[PUT-/api/users/admin/permissions-user.permissions_change] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[DELETE-/api/streams/aabbccddeeff001122334455/rules/rr-stream_rule.delete] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[PUT-/api/streams/aabbccddeeff001122334455/rules/rr-stream_rule.modify] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[DELETE-/api/streams/aabbccddeeff001122334455-stream.delete] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[DELETE-/api/system/indices/index_sets/aabbccddeeff001122334455-indexset.delete] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[PUT-/api/system/inputs/aabbccddeeff001122334455/extractors/xx-extractor.modify] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[DELETE-/api/events/definitions/aabbccddeeff001122334455-event.delete] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[DELETE-/api/system/pipelines/rule/abc-pipeline_rule.delete] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[POST-/api/system/sessions-auth.login] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[DELETE-/api/system/sessions/x-auth.logout] PASSED
tests/test_audit_operation_labels.py::test_operation_is_the_most_specific_match[POST-/api/views/search-search.create] PASSED
tests/test_audit_operation_labels.py::test_token_operations_are_sensitive PASSED
tests/test_audit_operation_labels.py::test_token_target_names_the_token_without_leaking_it PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/users/bob] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/users/bob] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[POST-/api/users/local:admin/tokens/ci] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/users/local:admin/tokens/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[POST-/api/system/sessions] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/system/sessions/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/streams/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/system/inputs/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/system/inputs/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/cluster/inputstates/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/cluster/inputstates/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/system/inputstates/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/system/inputstates/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/system/indices/index_sets/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/system/indices/index_sets/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/system/pipelines/pipeline/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/system/pipelines/pipeline/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/plugins/org.graylog.plugins.pipelineprocessor/system/pipelines/pipeline/x] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/dashboards/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/events/definitions/aabbccddeeff001122334455/schedule] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/events/definitions/aabbccddeeff001122334455/unschedule] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/events/definitions/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/events/definitions/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[POST-/api/system/authentication/services/backends] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[PUT-/api/system/authentication/services/backends/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[DELETE-/api/system/authentication/services/backends/aabbccddeeff001122334455] PASSED
tests/test_audit_operation_labels.py::test_sensitive_requests_are_stored_and_labelled[POST-/api/system/shutdown/shutdown] PASSED
tests/test_audit_operation_labels.py::test_every_sensitive_pattern_has_a_sample_request PASSED
tests/test_audit_user_change.py::test_the_change_lists_roles_added_and_removed_and_changed_fields PASSED
tests/test_audit_user_change.py::test_the_audit_entry_names_the_account_and_remembers_the_new_state PASSED
tests/test_audit_user_change.py::test_the_refreshed_name_cache_is_swapped_in PASSED
tests/test_backpressure_stop.py::test_guard_raises_backpressure_stop_and_does_not_notify 2026-12-30T03:18:44.172063Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
2026-12-30T03:18:44.172334Z [warning  ] export paused — Graylog backpressure signals=['JVM heap 99% (over the hard limit 90%)']
2026-12-30T03:18:44.173400Z [error    ] export stopped — backpressure did not clear signals=['JVM heap 99% (over the hard limit 90%)'] waited_sec=60
PASSED
tests/test_backpressure_stop.py::test_api_stop_ends_the_run_not_the_chunk[manual:api-1] 2026-12-30T03:18:44.231864Z [info     ] Export started                 chunks=3 job_id=j1 time_from='2026-07-01 00:00:00' time_to='2026-07-01 03:00:00'
2026-12-30T03:18:44.232488Z [info     ] Total records to export        streams=None time_from='2026-07-01 00:00:00' time_to='2026-07-01 03:00:00' total=3
2026-12-30T03:18:44.235698Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_api_stop_ends_the_run_not0/arch/s1/all/2026/07/01/s1_all_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:18:44.238719Z [error    ] Export failed                  error='Source load did not drain for over 30 minutes (JVM heap 92%) 1 record(s) were archived in this run before the stop and stay archived; the next run continues from there.' job_id=j1
PASSED
tests/test_backpressure_stop.py::test_api_stop_ends_the_run_not_the_chunk[scheduled:api:auto-export-0] 2026-12-30T03:18:44.301451Z [info     ] Export started                 chunks=3 job_id=j1 time_from='2026-07-01 00:00:00' time_to='2026-07-01 03:00:00'
2026-12-30T03:18:44.302017Z [info     ] Total records to export        streams=None time_from='2026-07-01 00:00:00' time_to='2026-07-01 03:00:00' total=3
2026-12-30T03:18:44.310046Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_api_stop_ends_the_run_not1/arch/s1/all/2026/07/01/s1_all_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:18:44.315309Z [error    ] Export failed                  error='Source load did not drain for over 30 minutes (JVM heap 92%) 1 record(s) were archived in this run before the stop and stay archived; the next run continues from there.' job_id=j1
PASSED
tests/test_backpressure_stop.py::test_os_stop_ends_the_run_not_the_index[manual:opensearch-1] 2026-12-30T03:18:44.369041Z [info     ] Index sets resolved for export covered=1 prefixes=['graylog'] skipped=[]
2026-12-30T03:18:44.369372Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:18:44.369528Z [info     ] Found indices                  count=3 prefix=graylog
2026-12-30T03:18:44.369642Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:18:44.370089Z [info     ] Index time range               docs=6 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 02:59:59' index=graylog_0
2026-12-30T03:18:44.370948Z [info     ] Index time range               docs=6 idx_from='2026-07-02 00:00:00' idx_to='2026-07-02 02:59:59' index=graylog_1
2026-12-30T03:18:44.371516Z [info     ] Export plan built              grand_total_docs=12 indices=2 prefixes=1
2026-12-30T03:18:44.371806Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:18:44.374200Z [error    ] OpenSearch export failed       error='Source load did not drain for over 30 minutes (output buffer rising) 0 record(s) were archived in this run before the stop and stay archived; the next run continues from there.'
PASSED
tests/test_backpressure_stop.py::test_os_stop_ends_the_run_not_the_index[scheduled:opensearch:x-0] 2026-12-30T03:18:44.449308Z [info     ] Index sets resolved for export covered=1 prefixes=['graylog'] skipped=[]
2026-12-30T03:18:44.449694Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:18:44.449868Z [info     ] Found indices                  count=3 prefix=graylog
2026-12-30T03:18:44.449985Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:18:44.450444Z [info     ] Index time range               docs=6 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 02:59:59' index=graylog_0
2026-12-30T03:18:44.451301Z [info     ] Index time range               docs=6 idx_from='2026-07-02 00:00:00' idx_to='2026-07-02 02:59:59' index=graylog_1
2026-12-30T03:18:44.451834Z [info     ] Export plan built              grand_total_docs=12 indices=2 prefixes=1
2026-12-30T03:18:44.452172Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:18:44.454788Z [error    ] OpenSearch export failed       error='Source load did not drain for over 30 minutes (output buffer rising) 0 record(s) were archived in this run before the stop and stay archived; the next run continues from there.'
PASSED
tests/test_backpressure_stop.py::test_scheduler_retries_a_stop_once_after_an_hour_then_notifies_once 2026-12-30T03:18:44.461388Z [warning  ] Scheduled export stopped because the source stayed under load; trying once more later retry_in_min=60 schedule=auto-export
2026-12-30T03:18:44.461651Z [error    ] Scheduled export stopped by backpressure; the next scheduled run continues retried=True schedule=auto-export
2026-12-30T03:18:44.461815Z [warning  ] Could not look for new archive gaps error="'ArchiveScheduler' object has no attribute '_gap_watch'"
PASSED
tests/test_backpressure_stop.py::test_scheduler_late_retry_that_succeeds_sends_nothing 2026-12-30T03:18:44.466940Z [warning  ] Scheduled export stopped because the source stayed under load; trying once more later retry_in_min=60 schedule=auto-export
2026-12-30T03:18:44.467274Z [warning  ] Could not look for new archive gaps error="'ArchiveScheduler' object has no attribute '_gap_watch'"
PASSED
tests/test_backpressure_stop.py::test_scheduler_with_late_retry_disabled_stops_at_once 2026-12-30T03:18:44.472700Z [error    ] Scheduled export stopped by backpressure; the next scheduled run continues retried=False schedule=auto-export
2026-12-30T03:18:44.472966Z [warning  ] Could not look for new archive gaps error="'ArchiveScheduler' object has no attribute '_gap_watch'"
PASSED
tests/test_backpressure_stop.py::test_other_failures_keep_the_quick_retries 2026-12-30T03:18:44.477969Z [warning  ] Scheduled export failed, retrying attempt=1 error='database is locked' max=3 retry_in=60
2026-12-30T03:18:44.480230Z [warning  ] Scheduled export failed, retrying attempt=2 error='database is locked' max=3 retry_in=60
2026-12-30T03:18:44.482340Z [error    ] Scheduled export failed after all retries attempts=3 error='database is locked'
2026-12-30T03:18:44.482671Z [warning  ] Could not look for new archive gaps error="'ArchiveScheduler' object has no attribute '_gap_watch'"
PASSED
tests/test_bulk_import.py::test_reserved_fields_stripped PASSED
tests/test_bulk_import.py::test_index_name_is_deflector PASSED
tests/test_bulk_import.py::test_index_name_no_timestamp PASSED
tests/test_bulk_import.py::test_stream_rewrite PASSED
tests/test_bulk_import.py::test_marker_field_injected PASSED
tests/test_bulk_import.py::test_dedup_id_uses_gl2_message_id PASSED
tests/test_bulk_import.py::test_dedup_none_no_id PASSED
tests/test_bulk_import.py::TestTimestampNormalisation::test_iso_z_becomes_native PASSED
tests/test_bulk_import.py::TestTimestampNormalisation::test_iso_without_millis PASSED
tests/test_bulk_import.py::TestTimestampNormalisation::test_timezone_offset_converts_to_utc PASSED
tests/test_bulk_import.py::TestTimestampNormalisation::test_native_format_passes_through_unchanged PASSED
tests/test_bulk_import.py::TestTimestampNormalisation::test_garbage_is_left_for_reconciliation_to_report PASSED
tests/test_bulk_import.py::TestTimestampNormalisation::test_bulk_body_applies_the_normalisation PASSED
tests/test_bulk_streaming.py::test_iter_batches_streams_in_batch_sized_chunks PASSED
tests/test_bulk_streaming.py::test_count_messages_uses_header_not_full_read PASSED
tests/test_bulk_streaming.py::test_import_path_never_calls_whole_file_loader 2026-12-30T03:18:44.587210Z [info     ] Bulk import starting           archives=1 batch_docs=50 indices_to_create=1 target_pattern=graylog total_messages=120
2026-12-30T03:18:44.592293Z [warning  ] Could not verify documents at the destination error="'_C' object has no attribute 'post'"
2026-12-30T03:18:44.592691Z [info     ] Bulk import completed          archives=1 at_destination=-1 duration=0.0s failed=0 indexed=120 sent=120
PASSED
tests/test_bulk_streaming.py::test_corrupt_archive_does_not_abort_whole_run 2026-12-30T03:18:44.607795Z [info     ] Bulk import starting           archives=2 batch_docs=5 indices_to_create=1 target_pattern=graylog total_messages=11
2026-12-30T03:18:44.609994Z [warning  ] Could not verify documents at the destination error="'_C' object has no attribute 'post'"
2026-12-30T03:18:44.610238Z [info     ] Bulk import completed          archives=2 at_destination=-1 duration=0.0s failed=0 indexed=11 sent=11
PASSED
tests/test_bulk_streaming.py::test_bulk_body_capped_by_bytes_not_just_doc_count PASSED
tests/test_bulk_streaming.py::test_single_oversized_doc_still_sent PASSED
tests/test_bulk_streaming.py::test_byte_cap_loses_no_documents 2026-12-30T03:18:45.399050Z [info     ] Bulk import starting           archives=1 batch_docs=10000 indices_to_create=1 target_pattern=graylog total_messages=400
2026-12-30T03:18:45.702828Z [warning  ] Could not verify documents at the destination error="'_C' object has no attribute 'post'"
2026-12-30T03:18:45.703167Z [info     ] Bulk import completed          archives=1 at_destination=-1 duration=0.3s failed=0 indexed=400 sent=400
PASSED
tests/test_capture_width.py::test_the_right_edge_is_in_the_picture[300-] PASSED
tests/test_capture_width.py::test_the_right_edge_is_in_the_picture[1000-] PASSED
tests/test_capture_width.py::test_the_right_edge_is_in_the_picture[1000-overflow-x:auto] PASSED
tests/test_capture_width.py::test_a_page_wider_than_the_limit_stops_at_it PASSED
tests/test_case_evidence.py::test_a_saved_conversation_becomes_separate_items 2026-12-30T03:19:11.599627Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:11.600462Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:11.689385Z [info     ] Audit                          action=ai_conversation_to_case detail='conversation=1 case=1 title=SSH 暴力破解 items=conversation:1,html:1,logs:2,manifest:1,mermaid:1,queries:1' ip=testclient user=localadmin
PASSED
tests/test_case_evidence.py::test_not_signed_in_saves_everything_but_the_messages 2026-12-30T03:19:12.392807Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:12.393739Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:12.440859Z [info     ] Audit                          action=ai_conversation_to_case detail='conversation=1 case=1 title=SSH 暴力破解 items=conversation:1,html:1,logs:2,manifest:1,mermaid:1,queries:1' ip=testclient user=localadmin
PASSED
tests/test_case_evidence.py::test_summary_pdfs_of_the_conversation_are_copied 2026-12-30T03:19:13.228551Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:13.229976Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:13.278998Z [info     ] Audit                          action=ai_conversation_to_case detail='conversation=1 case=1 title=SSH 暴力破解 items=conversation:1,html:1,logs:2,manifest:1,mermaid:1,queries:1,summary_pdf:1' ip=testclient user=localadmin
2026-12-30T03:19:13.305389Z [info     ] Audit                          action=security_case_evidence_downloaded detail='case=1 item=7 kind=summary_pdf sha256=d663640088750cf16276d623c2588d7233f2b84b45f4b2e20832f47b16aa5618' ip=testclient user=localadmin
PASSED
tests/test_case_evidence.py::test_matching_messages_are_saved_compressed_with_a_manifest 2026-12-30T03:19:14.040014Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:14.041745Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:14.105836Z [info     ] Audit                          action=ai_conversation_to_case detail='conversation=1 case=1 title=SSH 暴力破解 items=conversation:1,html:1,logs:2,manifest:1,mermaid:1,queries:1' ip=testclient user=localadmin
2026-12-30T03:19:14.388973Z [info     ] Audit                          action=security_case_evidence_downloaded detail='case=1 item=5 kind=logs sha256=acb970c66f2e106ea8845b87bf2d25a59bca431aeb6c8e00ab466ca804ec3094' ip=testclient user=localadmin
PASSED
tests/test_case_evidence.py::test_the_total_limit_skips_the_rest 2026-12-30T03:19:15.563931Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:15.564918Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:15.625745Z [info     ] Audit                          action=ai_conversation_to_case detail='conversation=1 case=1 title=SSH 暴力破解 items=conversation:1,html:1,logs:2,manifest:1,mermaid:1,queries:1' ip=testclient user=localadmin
PASSED
tests/test_case_evidence.py::test_a_failing_query_is_recorded_not_raised 2026-12-30T03:19:16.356122Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:16.356996Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:16.398896Z [info     ] Audit                          action=ai_conversation_to_case detail='conversation=1 case=1 title=SSH 暴力破解 items=conversation:1,html:1,logs:2,manifest:1,mermaid:1,queries:1' ip=testclient user=localadmin
2026-12-30T03:19:16.489723Z [warning  ] Case evidence: a query could not be fetched artifact=5 case=1 error=RuntimeError
2026-12-30T03:19:16.570204Z [warning  ] Case evidence: a query could not be fetched artifact=6 case=1 error=RuntimeError
PASSED
tests/test_case_evidence.py::test_case_routes_show_and_guard_the_items 2026-12-30T03:19:17.243833Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:17.244770Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:17.291320Z [info     ] Audit                          action=ai_conversation_to_case detail='conversation=1 case=1 title=SSH 暴力破解 items=conversation:1,html:1,logs:2,manifest:1,mermaid:1,queries:1' ip=testclient user=localadmin
PASSED
tests/test_case_evidence.py::test_the_table_is_added_to_an_old_database PASSED
tests/test_case_evidence.py::test_evidence_is_kept_out_of_git PASSED
tests/test_case_evidence.py::test_the_conversation_renders_inert PASSED
tests/test_case_evidence.py::test_the_markdown_report_lists_the_evidence PASSED
tests/test_case_evidence.py::test_the_same_query_asked_again_is_saved_once PASSED
tests/test_case_evidence.py::test_a_collecting_query_says_whether_it_waits_or_how_far_it_has_read PASSED
tests/test_case_evidence_full.py::test_find_fields_word_is_part_of_the_search PASSED
tests/test_case_evidence_full.py::test_stream_ids_are_part_of_the_search_and_names_get_no_link PASSED
tests/test_case_evidence_full.py::test_a_stream_search_opens_with_the_stream_selected PASSED
tests/test_case_evidence_full.py::test_everything_opens_as_an_empty_graylog_search PASSED
tests/test_case_evidence_full.py::test_a_step_that_found_nothing_says_so PASSED
tests/test_case_evidence_full.py::test_stream_names_are_resolved_before_the_call PASSED
tests/test_case_evidence_full.py::test_only_message_searches_get_one PASSED
tests/test_case_evidence_full.py::test_a_found_word_links_to_the_fields_it_was_found_in PASSED
tests/test_case_evidence_full.py::test_mcp_graylog_discover_fields_and_its_rewrites PASSED
tests/test_case_evidence_full.py::test_a_condition_added_to_an_or_query_applies_to_all_of_it PASSED
tests/test_case_evidence_full.py::test_the_link_searches_the_word_and_each_place_it_was_found PASSED
tests/test_case_evidence_full.py::test_the_case_keeps_the_messages_of_the_same_search PASSED
tests/test_case_evidence_full.py::test_the_page_shows_and_copies_the_whole_search PASSED
tests/test_case_evidence_full.py::test_full_save_writes_every_message 2026-12-30T03:19:18.438615Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:18.439647Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:18.516750Z [info     ] Case evidence: full save done  artifact=2 bytes=14471 case=1 messages=2500
PASSED
tests/test_case_evidence_full.py::test_full_save_cancelled_leaves_no_file 2026-12-30T03:19:19.642384Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:19.646065Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_case_evidence_full.py::test_full_save_stops_at_the_case_size_and_keeps_what_it_has 2026-12-30T03:19:20.353322Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:20.354253Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:20.387899Z [info     ] Case evidence: full save done  artifact=2 bytes=630 case=1 messages=100
PASSED
tests/test_case_evidence_full.py::test_full_save_is_refused_when_it_cannot_be_done 2026-12-30T03:19:21.064761Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:21.066482Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_case_evidence_full.py::test_a_restart_drops_the_half_written_file 2026-12-30T03:19:21.739134Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:21.740106Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_case_evidence_full.py::test_full_save_routes 2026-12-30T03:19:22.475884Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:22.476940Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:22.642113Z [info     ] Audit                          action=security_case_evidence_full_save detail='case=1 item=1 new=2 server=s1 messages=2500' ip=testclient user=localadmin
PASSED
tests/test_case_evidence_full.py::test_the_archives_holding_the_range_are_named 2026-12-30T03:19:23.969884Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:23.971485Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_case_evidence_full.py::test_the_case_page_offers_it PASSED
tests/test_case_evidence_full.py::test_startup_marks_evidence_a_restart_cut 2026-12-30T03:19:24.646430Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:24.649020Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:24.723441Z [info     ] Marked interrupted case evidence cases=1
PASSED
tests/test_case_evidence_full.py::test_a_widened_query_where_the_word_was_found_is_kept_whole PASSED
tests/test_chart_extremes.py::test_every_case_was_drawn PASSED
tests/test_chart_extremes.py::test_no_attribute_is_nan_infinite_or_undefined PASSED
tests/test_chart_extremes.py::test_no_shape_has_a_negative_size PASSED
tests/test_chart_extremes.py::test_every_data_point_gets_a_visible_mark_inside_the_drawing PASSED
tests/test_chart_extremes.py::test_sparkline_points_stay_inside_their_box PASSED
tests/test_clause_limit.py::test_the_limit_is_read_from_the_refusal_itself PASSED
tests/test_clause_limit.py::test_cluster_settings_transient_beats_persistent_beats_the_node_value PASSED
tests/test_clause_limit.py::test_read_from_opensearch_when_this_server_has_a_connection PASSED
tests/test_clause_limit.py::test_without_opensearch_the_default_of_what_runs_is_used_and_said 2026-12-30T03:19:29.171315Z [info     ] Data Node list not readable    error=403
PASSED
tests/test_clause_limit.py::test_an_unreadable_opensearch_falls_back_to_what_a_refusal_said 2026-12-30T03:19:29.175228Z [info     ] OpenSearch setting not readable error='connection refused' server=s1 setting=indices.query.bool.max_clause_count
PASSED
tests/test_clause_limit.py::test_levels_follow_the_refusal_rule PASSED
tests/test_clause_limit.py::test_field_check_judges_against_the_read_limit_and_stores_it PASSED
tests/test_clause_limit.py::test_the_page_shows_the_stored_limit_and_rejudges_a_check_stored_by_1_42_0 PASSED
tests/test_clause_limit.py::test_ai_scopes_bare_words_by_this_clusters_limit PASSED
tests/test_clause_limit.py::test_a_refusal_teaches_the_limit PASSED
tests/test_clause_limit.py::test_nothing_hardcodes_2048_any_more PASSED
tests/test_clause_limit.py::test_the_index_limit_is_read_per_index_set_and_judged_apart_from_the_search_limit PASSED
tests/test_clause_limit.py::test_index_limits_ask_the_write_aliases_and_never_fail_the_check 2026-12-30T03:19:29.428179Z [info     ] OpenSearch setting not readable error=no server=s1 setting=index.mapping.total_fields.limit
PASSED
tests/test_cleanup_race.py::test_grace_seconds_defined PASSED
tests/test_cleanup_race.py::test_recent_file_skipped PASSED
tests/test_cleanup_race.py::test_old_file_not_skipped PASSED
tests/test_cleanup_schedule_retention.py::test_schedule_retention_days_is_used 2026-12-30T03:19:29.456339Z [info     ] Scheduled cleanup completed    bytes_freed=0 files_deleted=0 retention_days=200 retention_source=schedule
PASSED
tests/test_cleanup_schedule_retention.py::test_falls_back_to_config_when_schedule_has_none 2026-12-30T03:19:29.474041Z [info     ] Scheduled cleanup completed    bytes_freed=0 files_deleted=0 retention_days=1095 retention_source=config.yaml
PASSED
tests/test_cleanup_schedule_retention.py::test_bad_config_json_does_not_break_cleanup 2026-12-30T03:19:29.487710Z [warning  ] Could not read the schedule's retention setting; falling back to config.yaml error='Expecting property name enclosed in double quotes: line 1 column 2 (char 1)' schedule=auto-cleanup
2026-12-30T03:19:29.488202Z [info     ] Scheduled cleanup completed    bytes_freed=0 files_deleted=0 retention_days=1095 retention_source=config.yaml
PASSED
tests/test_cleanup_schedule_retention.py::test_upgrade_does_not_shorten_retention_and_delete_data 2026-12-30T03:19:29.496137Z [warning  ] Cleanup schedule retention set back to retention.retention_days — it is shorter and was not saved by this version, so it may date from before cleanup schedules honoured their own value, and honouring it now could delete archives that version was keeping. Set it again in the Schedules page if the shorter retention is what you want; from then on it is kept. now_in_force=1095 schedule=auto-cleanup was_shown=200
PASSED
tests/test_cleanup_schedule_retention.py::test_longer_stored_retention_is_kept_it_only_retains_more PASSED
tests/test_cleanup_schedule_retention.py::test_equal_values_are_untouched PASSED
tests/test_cleanup_schedule_retention.py::test_schedule_without_retention_is_untouched PASSED
tests/test_cleanup_schedule_retention.py::test_retention_saved_from_the_ui_survives_a_restart 2026-12-30T03:19:29.520559Z [warning  ] Cleanup schedule retention set back to retention.retention_days — it is shorter and was not saved by this version, so it may date from before cleanup schedules honoured their own value, and honouring it now could delete archives that version was keeping. Set it again in the Schedules page if the shorter retention is what you want; from then on it is kept. now_in_force=1095 schedule=auto-cleanup was_shown=150
PASSED
tests/test_cleanup_schedule_retention.py::test_retention_saved_through_the_api_survives_the_startup_reconciliation 2026-12-30T03:19:30.088852Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:30.090183Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:30.126960Z [info     ] Schedule registered            cron='0 4 1 * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:19:30.127251Z [info     ] Audit                          action=schedule_saved detail='name=auto-cleanup cron=0 4 1 * *' ip=testclient user=localadmin
PASSED
tests/test_clear_index_set_route.py::test_list_index_sets_route_returns_200 2026-12-30T03:19:31.111099Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:31.111875Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_clear_index_set_route.py::test_list_falls_back_to_stored_import_defaults 2026-12-30T03:19:31.788672Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:31.789650Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_clear_index_set_route.py::test_masked_password_is_reconciled_not_sent_literally 2026-12-30T03:19:32.412176Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:32.413172Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_clear_index_set_route.py::test_clear_requires_matching_confirmation 2026-12-30T03:19:33.338701Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:33.339560Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_clear_index_set_route.py::test_clear_refuses_internal_index_set_by_id 2026-12-30T03:19:34.124339Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:34.125425Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_clear_index_set_route.py::test_clear_happy_path_keeps_the_write_index 2026-12-30T03:19:35.204385Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:35.205270Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:19:38.260566Z [warning  ] Cleared index set before import deleted=1 failed=0 index_set=graylog kept_write_index=graylog_2
2026-12-30T03:19:38.261063Z [info     ] Audit                          action=graylog_index_set_cleared detail='prefix=graylog deleted=1 bytes_freed=111' ip=testclient user=localadmin
PASSED
tests/test_clear_index_set_route.py::test_missing_index_set_id_is_a_400 2026-12-30T03:19:38.869778Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:19:38.870772Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_clear_index_set_route.py::test_endpoints_require_authentication PASSED
tests/test_cli_commands.py::test_all_commands_registered PASSED
tests/test_cli_commands.py::test_hash_password_help PASSED
tests/test_cli_commands.py::test_hash_password_prints_a_hash_that_signs_in PASSED
tests/test_cli_commands.py::test_root_warning PASSED
tests/test_cluster_ops.py::test_parse_reads_field_type_and_value PASSED
tests/test_cluster_ops.py::test_parse_names_a_type_race_and_a_too_long_value PASSED
tests/test_cluster_ops.py::test_other_failures_keep_a_short_reason PASSED
tests/test_cluster_ops.py::test_pin_type_takes_every_value_seen[float / long-double] PASSED
tests/test_cluster_ops.py::test_pin_type_takes_every_value_seen[types1-double] PASSED
tests/test_cluster_ops.py::test_pin_type_takes_every_value_seen[long-string] PASSED
tests/test_cluster_ops.py::test_pin_type_takes_every_value_seen[date-string] PASSED
tests/test_cluster_ops.py::test_pin_type_takes_every_value_seen[types4-string] PASSED
tests/test_cluster_ops.py::test_pin_type_takes_every_value_seen[types5-string] PASSED
tests/test_cluster_ops.py::test_pin_type_takes_every_value_seen[-string] PASSED
tests/test_cluster_ops.py::test_pin_type_takes_every_value_seen[None-string] PASSED
tests/test_cluster_ops.py::test_shape[5-int] PASSED
tests/test_cluster_ops.py::test_shape[2200664-int] PASSED
tests/test_cluster_ops.py::test_shape[1.5-float] PASSED
tests/test_cluster_ops.py::test_shape[1e3-float] PASSED
tests/test_cluster_ops.py::test_shape[2026-12-17T01:02:03.000Z-iso_date] PASSED
tests/test_cluster_ops.py::test_shape[Dec 17 14:47:09-syslog_date] PASSED
tests/test_cluster_ops.py::test_shape[Dec  7 04:40:27-syslog_date] PASSED
tests/test_cluster_ops.py::test_shape[e049ff0f-03f3-4504-b6eb-502e3307d046-uuid] PASSED
tests/test_cluster_ops.py::test_shape[10.0.0.1-ip] PASSED
tests/test_cluster_ops.py::test_shape[true-bool] PASSED
tests/test_cluster_ops.py::test_shape[-empty] PASSED
tests/test_cluster_ops.py::test_shape[hello-text] PASSED
tests/test_cluster_ops.py::test_fits PASSED
tests/test_cluster_ops.py::test_infer_certain_when_a_sender_sent_the_same_value PASSED
tests/test_cluster_ops.py::test_infer_likely_by_shape_and_only_sender PASSED
tests/test_cluster_ops.py::test_infer_unknown_and_empty_value_rows_ignored PASSED
tests/test_cluster_ops.py::test_index_set_for_longest_prefix PASSED
tests/test_cluster_ops.py::test_compound_types_and_levels PASSED
tests/test_cluster_ops.py::test_pin_refuses_graylog_fields PASSED
tests/test_cluster_ops.py::test_exists_query_escapes PASSED
tests/test_cluster_ops.py::test_run_reads_new_failures_infers_and_notifies_once 2026-12-30T03:19:39.829418Z [info     ] Data Node list not readable    error=/api/system/cluster/datanodes
2026-12-30T03:19:39.838461Z [info     ] Data Node list not readable    error=/api/system/cluster/datanodes
PASSED
tests/test_cluster_ops.py::test_first_run_reads_only_the_last_day 2026-12-30T03:19:39.912674Z [info     ] Data Node list not readable    error=/api/system/cluster/datanodes
PASSED
tests/test_cluster_ops.py::test_a_second_run_never_counts_the_same_failure_twice 2026-12-30T03:19:40.011698Z [info     ] Data Node list not readable    error=/api/system/cluster/datanodes
PASSED
tests/test_cluster_ops.py::test_busy_server_is_not_checked_twice PASSED
tests/test_cluster_ops.py::test_unknown_sender_is_notified_once 2026-12-30T03:19:40.095991Z [info     ] Data Node list not readable    error=/api/system/cluster/datanodes
2026-12-30T03:19:40.102312Z [info     ] Data Node list not readable    error=/api/system/cluster/datanodes
PASSED
tests/test_cluster_ops.py::test_digest_rows PASSED
tests/test_cluster_ops.py::test_page_data_and_settings PASSED
tests/test_cluster_ops.py::test_pin_needs_a_graylog_sign_in_and_refuses_bad_input PASSED
tests/test_cluster_ops.py::test_pin_puts_one_custom_mapping_without_rotation PASSED
tests/test_cluster_ops.py::test_pin_several_fields_records_those_set_before_a_failure PASSED
tests/test_cluster_ops.py::test_a_type_race_is_offered_as_a_decimal_number PASSED
tests/test_cluster_ops.py::test_a_pinned_field_is_shown_as_pinned_not_offered_again PASSED
tests/test_cluster_ops.py::test_pinned_fields_are_read_and_a_refusal_is_not_an_error 2026-12-30T03:19:40.647849Z [info     ] Custom field types not read    error='unknown filter' index_set=bad
PASSED
tests/test_cluster_ops.py::test_pin_refuses_graylog_internal_index_sets PASSED
tests/test_cluster_ops.py::test_schedule_registers_only_when_on PASSED
tests/test_cluster_ops.py::test_notification_text_in_three_languages PASSED
tests/test_cluster_ops.py::test_the_page_has_one_task_per_tab PASSED
tests/test_concurrent_db_writes.py::test_update_schedule_last_run_does_not_race_with_update_job PASSED
tests/test_concurrent_db_writes.py::test_backfill_audit_usernames_locks_against_writers PASSED
tests/test_concurrent_db_writes.py::test_cleanup_stale_running_jobs_marks_running_as_failed PASSED
tests/test_concurrent_db_writes.py::test_backfill_skips_blank_pairs_and_no_default PASSED
tests/test_config.py::test_default_settings PASSED
tests/test_config.py::test_config_search_paths PASSED
tests/test_config.py::test_load_from_file PASSED
tests/test_config.py::test_web_config_local_admin PASSED
tests/test_config.py::test_null_toplevel_keys_use_defaults PASSED
tests/test_config_writer.py::test_update_config_creates_and_preserves_other_keys PASSED
tests/test_config_writer.py::test_update_config_atomic_leaves_no_tempfile PASSED
tests/test_config_writer.py::test_update_config_missing_file_starts_empty PASSED
tests/test_config_writer.py::test_update_config_failure_leaves_original_intact PASSED
tests/test_config_writer.py::test_reconcile_secret_keeps_stored_when_masked_or_empty PASSED
tests/test_config_writer.py::test_mask_output_is_always_recognised_by_reconcile PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[contentpacks/mail.contentpack.json-data] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[notes.json-data] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[docs/backup.txt-data] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[wrapped.json-data] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[readme_extra.md-data] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[bundle.zip-data] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[innocent.dat-data] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[backup.tar.gz-data] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[build_mail_content_pack.py-print('x')\n] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[\u5ba2\u6236\u4ea4\u4ed8\u5305/a.txt-x\n] PASSED
tests/test_contentpack_guard.py::test_commit_is_refused[contrib/graylog-parsing/src/x.py-print('x')\n] PASSED
tests/test_contentpack_guard.py::test_ordinary_files_pass PASSED
tests/test_contentpack_guard.py::test_no_verify_commit_is_still_stopped_at_push PASSED
tests/test_contentpack_guard.py::test_pack_added_then_removed_is_stopped_at_push PASSED
tests/test_contentpack_guard.py::test_new_branch_push_is_checked PASSED
tests/test_contentpack_guard.py::test_consent_lets_only_the_named_file_through PASSED
tests/test_contentpack_guard.py::test_guard_that_cannot_run_blocks PASSED
tests/test_contentpack_guard.py::test_preflight_catches_a_clone_without_hooks PASSED
tests/test_contentpack_guard.py::test_preflight_catches_a_pack_already_in_the_clone PASSED
tests/test_contentpack_guard.py::test_preflight_honours_consent_for_those_paths_only PASSED
tests/test_contentpack_guard.py::test_gate_forwards_a_clean_push PASSED
tests/test_contentpack_guard.py::test_gate_refuses_with_no_verify_and_upstream_stays_clean[a.contentpack.json-data] PASSED
tests/test_contentpack_guard.py::test_gate_refuses_with_no_verify_and_upstream_stays_clean[renamed.txt-data] PASSED
tests/test_contentpack_guard.py::test_gate_refuses_with_no_verify_and_upstream_stays_clean[b.zip-data] PASSED
tests/test_contentpack_guard.py::test_gate_sees_a_pack_buried_under_a_clean_tip PASSED
tests/test_contentpack_guard.py::test_gate_refuses_a_customer_name_even_with_consent[content] PASSED
tests/test_contentpack_guard.py::test_gate_refuses_a_customer_name_even_with_consent[with-digits] PASSED
tests/test_contentpack_guard.py::test_gate_refuses_a_customer_name_even_with_consent[commit-message] PASSED
tests/test_contentpack_guard.py::test_gate_refuses_a_customer_name_even_with_consent[file-name] PASSED
tests/test_contentpack_guard.py::test_gate_sees_a_customer_name_a_later_commit_removed PASSED
tests/test_contentpack_guard.py::test_gate_refuses_a_customer_name_in_a_tag_message PASSED
tests/test_contentpack_guard.py::test_names_check_fails_closed_without_its_list PASSED
tests/test_contentpack_guard.py::test_gate_covers_new_branches_and_tags PASSED
tests/test_contentpack_guard.py::test_gate_consent_reaches_the_receiving_side PASSED
tests/test_contentpack_guard.py::test_gate_keeps_force_push_and_branch_delete_working PASSED
tests/test_contentpack_guard.py::test_gate_reports_a_refusal_from_upstream PASSED
tests/test_contentpack_guard.py::test_gate_fails_closed_when_the_guard_is_gone PASSED
tests/test_contentpack_guard.py::test_a_repository_without_a_gate_cannot_be_pushed PASSED
tests/test_contentpack_guard.py::test_preflight_catches_an_explicit_pushurl PASSED
tests/test_contentpack_guard.py::test_gate_forwards_with_its_own_key PASSED
tests/test_contentpack_guard.py::test_gate_add_gives_each_repository_its_own_key warning: You appear to have cloned an empty repository.
PASSED
tests/test_contentpack_guard.py::test_this_host_rewrites_every_github_push_to_the_gate PASSED
tests/test_contentpack_guard.py::test_consent_is_for_this_mcp_graylog_version PASSED
tests/test_contentpack_guard.py::test_the_publish_tree_holds_no_pack_but_the_published_ones PASSED
tests/test_contentpack_guard.py::test_consent_does_not_cover_an_address_or_credential_inside_the_pack PASSED
tests/test_contentpack_guard.py::test_a_credential_inside_a_pack_is_never_consentable[password] PASSED
tests/test_contentpack_guard.py::test_a_credential_inside_a_pack_is_never_consentable[api_key] PASSED
tests/test_contentpack_guard.py::test_a_credential_inside_a_pack_is_never_consentable[bearer] PASSED
tests/test_contentpack_guard.py::test_a_refusal_message_does_not_trip_the_gate_itself PASSED
tests/test_contentpack_guard.py::test_the_push_clone_location_gets_the_hooks PASSED
tests/test_contentpack_guard.py::test_audit_finds_a_pack_once_and_then_stays_quiet github audit: 1 repositories, 0 new, 0 not checked
PASSED
tests/test_contentpack_guard.py::test_audit_sees_a_pack_in_a_later_push_and_in_an_archive PASSED
tests/test_contentpack_guard.py::test_audit_leaves_an_ordinary_archive_alone github audit: 1 repositories, 0 new, 0 not checked
PASSED
tests/test_contentpack_guard.py::test_audit_that_cannot_look_never_reads_as_clean github audit: 0 repositories, 0 new, 1 not checked
COULD NOT CHECK repository list: network down
PASSED
tests/test_contentpack_guard.py::test_audit_does_not_call_code_a_pack_but_finds_one_escaped_in_a_string PASSED
tests/test_contentpack_guard.py::test_a_pack_holding_a_person_s_account_name_is_refused_even_with_consent PASSED
tests/test_context_check.py::test_page_above_server_says_fix_the_page PASSED
tests/test_context_check.py::test_small_server_without_a_page_number_says_fix_the_server PASSED
tests/test_context_check.py::test_between_min_and_recommended_is_a_warning PASSED
tests/test_context_check.py::test_big_enough_is_ok_and_a_lower_page_number_is_only_info PASSED
tests/test_context_check.py::test_model_maximum_below_need_says_change_the_model PASSED
tests/test_context_check.py::test_target_never_above_the_model_maximum PASSED
tests/test_context_check.py::test_ollama_not_loaded_and_unknown_are_to_be_checked PASSED
tests/test_context_check.py::test_a_real_question_over_the_window_names_the_side PASSED
tests/test_context_check.py::test_claude_is_not_judged PASSED
tests/test_context_check.py::test_needs_are_measured_from_the_code PASSED
tests/test_context_check.py::test_ollama_facts_loaded_and_model_maximum PASSED
tests/test_context_check.py::test_ollama_facts_not_loaded_is_a_guess PASSED
tests/test_context_check.py::test_llamacpp_facts_slots_and_training_size PASSED
tests/test_context_check.py::test_after_answer_records_a_request_over_the_window PASSED
tests/test_context_check.py::test_run_chat_reports_an_over_window_answer 2026-12-30T03:20:23.619674Z [info     ] Data Node list not readable    error='All connection attempts failed'
2026-12-30T03:20:23.720922Z [info     ] Graylog field list not readable; bare words left as they are error='All connection attempts failed' server=http://127.0.0.1:1
2026-12-30T03:20:23.826364Z [info     ] Graylog field types not readable; message and full_message treated as full text error='All connection attempts failed' server=http://127.0.0.1:1
PASSED
tests/test_conversation_title.py::test_short_question_is_kept_whole PASSED
tests/test_conversation_title.py::test_long_english_question_is_cut_at_a_word_and_marked PASSED
tests/test_conversation_title.py::test_text_without_spaces_is_cut_at_the_limit PASSED
tests/test_correlation.py::test_a_sequence_needs_its_order PASSED
tests/test_correlation.py::test_the_window_covers_the_whole_sequence PASSED
tests/test_correlation.py::test_within_limits_the_gap_to_the_step_before PASSED
tests/test_correlation.py::test_an_absent_step_between_two_others PASSED
tests/test_correlation.py::test_an_absent_last_step_waits_until_its_time_is_over PASSED
tests/test_correlation.py::test_different_values_are_counted_not_events PASSED
tests/test_correlation.py::test_one_event_is_not_two_steps PASSED
tests/test_correlation.py::test_used_events_make_no_second_finding PASSED
tests/test_correlation.py::test_any_order PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[0] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[1] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[2] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[3] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[4] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[5] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[6] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[7] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[8] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[9] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[10] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[11] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[12] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[13] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[14] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[15] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[16] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[17] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[18] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[19] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[20] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[21] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[22] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[23] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[24] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[25] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[26] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[27] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[28] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[29] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[30] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[31] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[32] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[33] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[34] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[35] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[36] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[37] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[38] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[39] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[40] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[41] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[42] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[43] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[44] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[45] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[46] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[47] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[48] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[49] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[50] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[51] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[52] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[53] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[54] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[55] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[56] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[57] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[58] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[59] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[60] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[61] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[62] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[63] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[64] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[65] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[66] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[67] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[68] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[69] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[70] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[71] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[72] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[73] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[74] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[75] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[76] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[77] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[78] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[79] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[80] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[81] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[82] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[83] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[84] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[85] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[86] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[87] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[88] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[89] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[90] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[91] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[92] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[93] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[94] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[95] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[96] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[97] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[98] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[99] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[100] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[101] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[102] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[103] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[104] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[105] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[106] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[107] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[108] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[109] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[110] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[111] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[112] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[113] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[114] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[115] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[116] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[117] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[118] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[119] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[120] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[121] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[122] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[123] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[124] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[125] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[126] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[127] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[128] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[129] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[130] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[131] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[132] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[133] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[134] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[135] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[136] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[137] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[138] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[139] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[140] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[141] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[142] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[143] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[144] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[145] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[146] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[147] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[148] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[149] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[150] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[151] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[152] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[153] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[154] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[155] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[156] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[157] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[158] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[159] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[160] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[161] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[162] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[163] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[164] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[165] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[166] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[167] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[168] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[169] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[170] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[171] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[172] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[173] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[174] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[175] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[176] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[177] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[178] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[179] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[180] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[181] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[182] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[183] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[184] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[185] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[186] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[187] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[188] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[189] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[190] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[191] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[192] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[193] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[194] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[195] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[196] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[197] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[198] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[199] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[200] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[201] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[202] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[203] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[204] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[205] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[206] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[207] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[208] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[209] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[210] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[211] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[212] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[213] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[214] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[215] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[216] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[217] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[218] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[219] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[220] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[221] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[222] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[223] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[224] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[225] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[226] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[227] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[228] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[229] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[230] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[231] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[232] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[233] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[234] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[235] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[236] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[237] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[238] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[239] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[240] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[241] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[242] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[243] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[244] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[245] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[246] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[247] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[248] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[249] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[250] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[251] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[252] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[253] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[254] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[255] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[256] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[257] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[258] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[259] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[260] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[261] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[262] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[263] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[264] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[265] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[266] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[267] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[268] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[269] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[270] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[271] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[272] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[273] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[274] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[275] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[276] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[277] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[278] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[279] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[280] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[281] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[282] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[283] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[284] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[285] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[286] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[287] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[288] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[289] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[290] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[291] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[292] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[293] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[294] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[295] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[296] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[297] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[298] PASSED
tests/test_correlation.py::test_the_first_completion_is_the_one_a_full_search_finds[299] PASSED
tests/test_correlation.py::test_yaml_round_trip PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad0-no steps] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad1-no title] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad2-Severity] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad3-Entity field] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad4-Time window] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad5-cannot be every message] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad6-every word needs a field] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad7-do happen] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad8-first step] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad9-time to wait] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad10-Two absent] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad11-At most 8] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad12-whole number] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad13-whole number] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad14-whole number] PASSED
tests/test_correlation.py::test_refused_rules_say_why[bad15-not a step] PASSED
tests/test_correlation.py::test_bad_yaml_is_refused[] PASSED
tests/test_correlation.py::test_bad_yaml_is_refused[x] PASSED
tests/test_correlation.py::test_bad_yaml_is_refused[- 1] PASSED
tests/test_correlation.py::test_bad_yaml_is_refused[a: [] PASSED
tests/test_correlation.py::test_bad_yaml_is_refused[title: x\n---\ntitle: y] PASSED
tests/test_correlation.py::test_bad_yaml_is_refused[a: &x 1\nb: *x] PASSED
tests/test_correlation.py::test_words_without_a_field[a:1 AND NOT b:"x y"-0] PASSED
tests/test_correlation.py::test_words_without_a_field[a:(1 OR 2 OR "x y")-0] PASSED
tests/test_correlation.py::test_words_without_a_field[a:[1 TO 5]-0] PASSED
tests/test_correlation.py::test_words_without_a_field[a:/x.*y/-0] PASSED
tests/test_correlation.py::test_words_without_a_field[_exists_:a-0] PASSED
tests/test_correlation.py::test_words_without_a_field[a:x\\ y-0] PASSED
tests/test_correlation.py::test_words_without_a_field[(a:1 OR b:2) AND c:3-0] PASSED
tests/test_correlation.py::test_words_without_a_field[a:>=5-0] PASSED
tests/test_correlation.py::test_words_without_a_field[foo-1] PASSED
tests/test_correlation.py::test_words_without_a_field[a:1 foo-1] PASSED
tests/test_correlation.py::test_words_without_a_field[NOT "dc2$"-1] PASSED
tests/test_correlation.py::test_words_without_a_field[a:1 OR *-0] PASSED
tests/test_correlation.py::test_the_same_account_in_two_spellings_meets PASSED
tests/test_correlation.py::test_a_step_nobody_has_ends_the_rule_early PASSED
tests/test_correlation.py::test_spellings_join_and_the_link_finds_every_step PASSED
tests/test_correlation.py::test_events_before_the_window_count_but_do_not_complete_again PASSED
tests/test_correlation.py::test_an_absent_step_read_in_part_claims_nothing_before_what_was_read PASSED
tests/test_correlation.py::test_candidates_are_limited_and_it_says_so PASSED
tests/test_correlation.py::test_overlapping_runs_find_an_attack_once PASSED
tests/test_correlation.py::test_a_gap_is_caught_up PASSED
tests/test_correlation.py::test_a_failed_rule_keeps_its_range_open_and_the_others_run PASSED
tests/test_correlation.py::test_the_query_limit_starts_with_the_rule_that_waited PASSED
tests/test_correlation.py::test_observe_mode_opens_no_incident PASSED
tests/test_correlation.py::test_versions_and_a_changed_rule_starts_fresh PASSED
tests/test_correlation.py::test_switching_on_again_does_not_catch_up PASSED
tests/test_correlation.py::test_backtest_days_and_incidents PASSED
tests/test_correlation.py::test_backtest_stops_at_its_limits_and_says_so PASSED
tests/test_correlation.py::test_backtest_waits_for_a_loaded_graylog PASSED
tests/test_correlation.py::test_sigma_backtest_counts_hours_over_the_threshold PASSED
tests/test_correlation.py::test_the_examples_are_valid_rules PASSED
tests/test_correlation.py::test_backtest_entity_times_carry_no_offset PASSED
tests/test_correlation_api.py::test_rule_flow 2026-12-30T03:20:27.705181Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_rule_flow0/config.yaml database=/dev/shm/jtp/full/test_rule_flow0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:20:27.709269Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:20:27.711285Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:20:27.711846Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:20:27.712688Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:20:27.713977Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:20:27.714990Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:20:27.719676Z [info     ] Scheduler started
2026-12-30T03:20:27.720212Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:20:27.720406Z [info     ] API Audit disabled
2026-12-30T03:20:27.722791Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:20:27.885798Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:27.886703Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:20:27.959448Z [info     ] Audit                          action=security_corr_added detail='rule=1 mode=observe title=Failures then success' ip=testclient user=localadmin
2026-12-30T03:20:28.016157Z [info     ] Audit                          action=security_corr_updated detail='rule=1 version=2' ip=testclient user=localadmin
2026-12-30T03:20:28.104507Z [info     ] Audit                          action=security_corr_updated detail='rule=1 back_to=1 version=3' ip=testclient user=localadmin
2026-12-30T03:20:28.164462Z [info     ] Audit                          action=security_corr_updated detail='rule=1 enabled=True mode=active' ip=testclient user=localadmin
2026-12-30T03:20:28.219132Z [info     ] Audit                          action=security_corr_added detail='rule=2 mode=observe title=Failures then success' ip=testclient user=localadmin
2026-12-30T03:20:28.346964Z [info     ] Audit                          action=security_corr_deleted detail='rule=2 title=Failures then success' ip=testclient user=localadmin
PASSED2026-12-30T03:20:28.417489Z [info     ] API Audit listener stopped
2026-12-30T03:20:28.418967Z [info     ] Scheduler stopped

tests/test_correlation_api.py::test_the_examples_can_be_saved_as_they_are 2026-12-30T03:20:29.074056Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_the_examples_can_be_saved0/config.yaml database=/dev/shm/jtp/full/test_the_examples_can_be_saved0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:20:29.076379Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:20:29.076966Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:20:29.079900Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:20:29.081971Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:20:29.083036Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:20:29.087478Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:20:29.096625Z [info     ] Scheduler started
2026-12-30T03:20:29.097763Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:20:29.098166Z [info     ] API Audit disabled
2026-12-30T03:20:29.127355Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:20:29.251081Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:29.253056Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:20:30.089560Z [info     ] Audit                          action=security_corr_added detail='rule=1 mode=observe title=Many login failures, then a successful login' ip=testclient user=localadmin
2026-12-30T03:20:30.103130Z [info     ] Audit                          action=security_corr_added detail='rule=2 mode=observe title=One source tries many accounts, then gets in' ip=testclient user=localadmin
2026-12-30T03:20:30.130948Z [info     ] Audit                          action=security_corr_added detail='rule=3 mode=observe title=An intrusion alert, then a login from the same address' ip=testclient user=localadmin
2026-12-30T03:20:30.189201Z [info     ] Audit                          action=security_corr_added detail='rule=4 mode=observe title=Web attack and intrusion alert from one address' ip=testclient user=localadmin
2026-12-30T03:20:30.237155Z [info     ] Audit                          action=security_corr_added detail='rule=5 mode=observe title=One account logs in to many hosts' ip=testclient user=localadmin
PASSED2026-12-30T03:20:30.256785Z [info     ] API Audit listener stopped
2026-12-30T03:20:30.260777Z [info     ] Scheduler stopped

tests/test_correlation_api.py::test_the_test_button_shows_where_a_rule_stops 2026-12-30T03:20:31.023614Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_the_test_button_shows_whe0/config.yaml database=/dev/shm/jtp/full/test_the_test_button_shows_whe0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:20:31.026782Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:20:31.027693Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:20:31.028351Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:20:31.029101Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:20:31.029963Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:20:31.030631Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:20:31.034904Z [info     ] Scheduler started
2026-12-30T03:20:31.035455Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:20:31.035717Z [info     ] API Audit disabled
2026-12-30T03:20:31.041373Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:20:31.187575Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:31.188633Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED2026-12-30T03:20:31.492814Z [info     ] API Audit listener stopped
2026-12-30T03:20:31.495911Z [info     ] Scheduler stopped

tests/test_correlation_api.py::test_backtest_flow 2026-12-30T03:20:32.401278Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_backtest_flow0/config.yaml database=/dev/shm/jtp/full/test_backtest_flow0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:20:32.402960Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:20:32.404023Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:20:32.404531Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:20:32.405161Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:20:32.408135Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:20:32.408831Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:20:32.412583Z [info     ] Scheduler started
2026-12-30T03:20:32.413126Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:20:32.413333Z [info     ] API Audit disabled
2026-12-30T03:20:32.420665Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:20:32.548776Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:32.552076Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:20:32.625918Z [info     ] Audit                          action=security_corr_added detail='rule=1 mode=observe title=Failures then success' ip=testclient user=localadmin
2026-12-30T03:20:32.719806Z [info     ] Audit                          action=security_rule_backtest detail='rule=corr:1 days=7' ip=testclient user=localadmin
2026-12-30T03:20:32.928911Z [info     ] Audit                          action=security_corr_updated detail='rule=1 version=2' ip=testclient user=localadmin
2026-12-30T03:20:32.957839Z [info     ] Audit                          action=security_rule_backtest detail='rule=corr:1 days=90' ip=testclient user=localadmin
2026-12-30T03:20:33.089199Z [info     ] Audit                          action=security_rule_backtest detail='rule=corr:1 stopped' ip=testclient user=localadmin
2026-12-30T03:20:33.190729Z [info     ] Audit                          action=security_rule_backtest detail='rule=corr:1 days=7' ip=testclient user=localadmin
2026-12-30T03:20:33.274820Z [warning  ] Rule backtest failed           detector=corr:1 error=boom
PASSED2026-12-30T03:20:33.298855Z [info     ] API Audit listener stopped
2026-12-30T03:20:33.301645Z [info     ] Scheduler stopped

tests/test_correlation_api.py::test_a_run_keeps_observed_findings_apart_from_incidents 2026-12-30T03:20:33.797228Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_a_run_keeps_observed_find0/config.yaml database=/dev/shm/jtp/full/test_a_run_keeps_observed_find0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:20:33.799176Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:20:33.800176Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:20:33.800909Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:20:33.801797Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:20:33.802526Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:20:33.802982Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:20:33.805958Z [info     ] Scheduler started
2026-12-30T03:20:33.806498Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:20:33.806725Z [info     ] API Audit disabled
2026-12-30T03:20:33.828611Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:20:33.943004Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:33.944010Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:20:33.977362Z [info     ] Audit                          action=security_corr_added detail='rule=1 mode=observe title=Failures then success' ip=testclient user=localadmin
2026-12-30T03:20:34.001494Z [info     ] Audit                          action=security_corr_updated detail='rule=1 enabled=True' ip=testclient user=localadmin
2026-12-30T03:20:34.113171Z [info     ] Security analysis finished     findings=0 notified=0 queries=10 server=log9 source=scheduled status=ok suppressed=0
2026-12-30T03:20:34.192899Z [info     ] Audit                          action=security_corr_updated detail='rule=1 mode=active' ip=testclient user=localadmin
2026-12-30T03:20:34.517926Z [info     ] Security analysis finished     findings=1 notified=1 queries=11 server=log9 source=scheduled status=ok suppressed=0
2026-12-30T03:20:34.673000Z [warning  ] Graylog index ranges not read  error='[Errno 111] Connection refused' server=log9
PASSED2026-12-30T03:20:34.780058Z [info     ] API Audit listener stopped
2026-12-30T03:20:34.798601Z [info     ] Scheduler stopped

tests/test_correlation_api.py::test_sigma_rules_have_observe_mode_and_a_backtest 2026-12-30T03:20:35.386683Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_sigma_rules_have_observe_0/config.yaml database=/dev/shm/jtp/full/test_sigma_rules_have_observe_0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:20:35.392023Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:20:35.392684Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:20:35.393118Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:20:35.394114Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:20:35.394767Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:20:35.395250Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:20:35.401405Z [info     ] Scheduler started
2026-12-30T03:20:35.401886Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:20:35.402068Z [info     ] API Audit disabled
2026-12-30T03:20:35.405863Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:20:35.554849Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:35.555886Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:20:35.598041Z [info     ] Audit                          action=security_sigma_added detail='rule=1 title=S' ip=testclient user=localadmin
2026-12-30T03:20:35.635784Z [info     ] Audit                          action=security_sigma_updated detail='rule=1 mode=observe' ip=testclient user=localadmin
2026-12-30T03:20:35.686681Z [info     ] Audit                          action=security_rule_backtest detail='rule=sigma:1 days=7' ip=testclient user=localadmin
PASSED2026-12-30T03:20:35.785259Z [info     ] API Audit listener stopped
2026-12-30T03:20:35.787257Z [info     ] Scheduler stopped

tests/test_correlation_api.py::test_the_notification_tells_the_steps PASSED
tests/test_cve_lookup.py::test_off_by_default_and_ready PASSED
tests/test_cve_lookup.py::test_only_cve_ids_are_accepted PASSED
tests/test_cve_lookup.py::test_real_answers_parse_into_a_short_record PASSED
tests/test_cve_lookup.py::test_only_the_cve_id_leaves_to_fixed_hosts PASSED
tests/test_cve_lookup.py::test_unknown_id_is_said_so PASSED
tests/test_cve_lookup.py::test_nvd_timeout_is_retried_once_then_named 2026-12-30T03:20:35.897559Z [info     ] NVD did not answer in time; asking once more cve=CVE-2026-142748
2026-12-30T03:20:35.910634Z [info     ] NVD did not answer in time; asking once more cve=CVE-2026-142748
PASSED
tests/test_cve_lookup.py::test_kev_catalog_is_cached_and_a_failed_refresh_keeps_it 2026-12-30T03:20:35.929619Z [warning  ] CISA KEV refresh failed; using the last catalog error='KEV answered HTTP 503'
PASSED
tests/test_cve_lookup.py::test_rate_limit_is_named PASSED
tests/test_cve_lookup.py::test_tool_is_offered_in_the_chat_only PASSED
tests/test_cve_lookup.py::test_tool_budget_and_no_graylog_rewrite 2026-12-30T03:20:35.972665Z [info     ] AI tool failed                 channel=chat error='Vulnerability lookup limit for one question reached (1); answer with what was found, and say what could not be checked.' tool=cve_lookup
2026-12-30T03:20:35.974429Z [info     ] AI tool failed                 channel=chat error='cve_ids takes CVE ids only, such as CVE-2021-44228 (refused: 10.0.0.5)' tool=cve_lookup
PASSED
tests/test_cve_lookup.py::test_call_record_keeps_id_score_kev_and_links_only 2026-12-30T03:20:35.981109Z [info     ] NVD did not answer in time; asking once more cve=CVE-2026-142748
PASSED
tests/test_cve_lookup.py::test_rules_are_added_only_when_offered PASSED
tests/test_cve_lookup.py::test_settings_routes_mask_the_key_and_audit PASSED
tests/test_dashboard_trends.py::test_trend_series PASSED
tests/test_dashboard_trends.py::test_the_page_draws_them_once_per_card PASSED
tests/test_database_datetime.py::test_naive_roundtrip PASSED
tests/test_database_datetime.py::test_utc_aware_roundtrip PASSED
tests/test_database_datetime.py::test_non_utc_aware_roundtrip PASSED
tests/test_database_datetime.py::test_none_passthrough PASSED
tests/test_database_datetime.py::test_str_to_dt_with_offset PASSED
tests/test_datanode.py::test_hosts_come_from_transport_address_and_skip_nodes_not_serving PASSED
tests/test_datanode.py::test_graylog_63_status_field_is_read_too PASSED
tests/test_datanode.py::test_listing_uses_the_endpoint_that_exists PASSED
tests/test_datanode.py::test_principal_is_unique_per_server PASSED
tests/test_datanode.py::test_plain_config_keeps_its_old_behaviour PASSED
tests/test_datanode.py::test_client_cert_sends_no_basic_auth_and_pins_the_ca PASSED
tests/test_datanode.py::test_missing_cert_file_is_a_clear_error PASSED
tests/test_datanode.py::test_cert_expiry_is_read_with_the_stdlib PASSED
tests/test_datanode.py::test_bundle_is_written_private_and_replaced_atomically PASSED
tests/test_datanode.py::test_renewal_starts_a_third_of_the_lifetime_before_expiry PASSED
tests/test_datanode.py::test_a_failed_renewal_keeps_the_working_certificate 2026-12-30T03:20:38.161801Z [warning  ] Data Node client certificate renewal failed error='Graylog down' server=g
PASSED
tests/test_datanode.py::test_only_refusals_a_new_certificate_can_cure_trigger_a_reissue PASSED
tests/test_datanode.py::test_only_certificate_blocks_are_picked_up_for_an_import_target PASSED
tests/test_datanode.py::test_bulk_and_preflight_route_opensearch_calls_through_the_config PASSED
tests/test_datanode.py::test_scheduled_os_run_falls_back_to_the_api_when_the_certificate_fails 2026-12-30T03:20:39.954939Z [info     ] Scheduled export config        days=180 index_set=None initial_from='2026-07-03 03:20:39.954025' mode=opensearch server=g streams=None to='2026-12-30 03:20:39.954025'
2026-12-30T03:20:39.957570Z [error    ] Data Node OpenSearch unusable — this scheduled run uses the Graylog API instead attempts=1 problem="Client error '403 Forbidden'" schedule=nightly server=g waited_sec=0
2026-12-30T03:20:39.957952Z [info     ] No resume point found (API), using full range stream=None
2026-12-30T03:20:39.958091Z [info     ] Scheduled export starting (API) streams=None time_from='2026-07-03 03:20:39.954025' time_to='2026-12-30 03:20:39.954025'
2026-12-30T03:20:39.958373Z [info     ] Scheduled export completed     chunks=0 index_sets_skipped=[] messages=0 skipped=0
PASSED
tests/test_datanode.py::test_daily_renewal_job_is_registered PASSED
tests/test_datanode.py::test_editing_a_server_keeps_its_data_node_certificate 2026-12-30T03:20:41.219020Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:41.219984Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:20:41.289153Z [info     ] Audit                          action=config_server_saved detail='server=a url=http://127.0.0.1:1' ip=testclient user=localadmin
PASSED
tests/test_datanode.py::test_connect_refuses_plain_http_and_unknown_servers 2026-12-30T03:20:41.991937Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:41.994875Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_datanode.py::test_disconnect_asks_before_turning_os_schedules_into_api_runs 2026-12-30T03:20:42.734347Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:42.735311Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:20:42.809432Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=os-a type=export
2026-12-30T03:20:42.809883Z [info     ] Audit                          action=schedule_saved detail='name=os-a cron=0 3 * * *' ip=testclient user=localadmin
2026-12-30T03:20:42.872895Z [info     ] Data Node OpenSearch access removed errors=[] server=a
2026-12-30T03:20:42.873472Z [info     ] Audit                          action=datanode_disconnected detail='server=a revoke_errors=' ip=testclient user=localadmin
PASSED
tests/test_datanode.py::test_ui_unlocks_os_direct_and_bulk_only_with_data_node_access PASSED
tests/test_datanode.py::test_connection_test_and_capacity_probes_keep_the_certificate PASSED
tests/test_datanode.py::test_issue_falls_back_to_a_single_role_on_graylog_63 PASSED
tests/test_datanode.py::test_two_connects_at_once_do_not_freeze_the_service PASSED
tests/test_datanode.py::test_server_names_that_would_share_a_certificate_are_refused PASSED
tests/test_datanode.py::test_a_replaced_ca_is_cured_by_a_new_certificate_but_a_wrong_hostname_is_not PASSED
tests/test_datanode.py::test_deleting_a_server_with_a_connected_data_node_is_refused 2026-12-30T03:20:44.682987Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:44.692211Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_datanode.py::test_a_scheduled_run_whose_block_vanished_uses_the_api PASSED
tests/test_datanode.py::test_an_unreachable_data_node_is_tried_again_after_1_2_and_5_minutes 2026-12-30T03:20:44.782844Z [warning  ] Data Node OpenSearch not reachable — trying again attempt=1 problem='All connection attempts failed' server=g wait_sec=60
2026-12-30T03:20:44.783174Z [warning  ] Data Node OpenSearch not reachable — trying again attempt=2 problem='All connection attempts failed' server=g wait_sec=120
2026-12-30T03:20:44.784057Z [warning  ] Data Node OpenSearch not reachable — trying again attempt=3 problem='All connection attempts failed' server=g wait_sec=300
PASSED
tests/test_datanode.py::test_the_first_success_ends_the_wait 2026-12-30T03:20:44.827749Z [warning  ] Data Node OpenSearch not reachable — trying again attempt=1 problem=ConnectTimeout server=g wait_sec=60
2026-12-30T03:20:44.828082Z [info     ] Data Node OpenSearch reachable again attempts=2 server=g waited_sec=60
PASSED
tests/test_datanode.py::test_a_refused_certificate_is_not_waited_for PASSED
tests/test_datanode.py::test_manual_runs_do_not_wait PASSED
tests/test_datanode.py::test_the_fallback_notification_says_how_long_it_waited PASSED
tests/test_db_rebuild.py::test_rebuild_dry_run 2026-12-30T03:20:47.136709Z [info     ] Would insert                   path=/tmp/tmpolnwt0jl/archives/server1/2026/01/test.json.gz server=test time_from=2026-01-01T00:00:00Z
PASSED
tests/test_db_rebuild.py::test_rebuild_actual PASSED
tests/test_db_rebuild.py::test_rebuild_skip_existing PASSED
tests/test_db_rebuild.py::test_backup_db PASSED
tests/test_db_rebuild.py::test_prune_backups PASSED
tests/test_export_busy_visibility.py::test_lock_state_is_readable_without_taking_it PASSED
tests/test_export_busy_visibility.py::test_trigger_export_refuses_a_busy_server PASSED
tests/test_export_busy_visibility.py::test_a_run_that_dies_before_the_exporter_still_leaves_a_row PASSED
tests/test_export_busy_visibility.py::test_the_safety_net_does_not_overwrite_a_real_row PASSED
tests/test_export_busy_visibility.py::test_the_safety_net_sanitises_secrets PASSED
tests/test_export_busy_visibility.py::test_the_safety_net_never_raises 2026-12-30T03:20:55.457319Z [warning  ] Could not record an unstarted export job error='db down' job=x
PASSED
tests/test_export_cancel_paths.py::test_flag_cancel_mid_index_never_records_a_partial_hour 2026-12-30T03:20:55.546753Z [info     ] Index sets resolved for export covered=1 prefixes=['graylog'] skipped=[]
2026-12-30T03:20:55.547117Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:20:55.547391Z [info     ] Found indices                  count=2 prefix=graylog
2026-12-30T03:20:55.547568Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:20:55.548047Z [info     ] Index time range               docs=12 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 02:59:59' index=graylog_0
2026-12-30T03:20:55.549295Z [info     ] Export plan built              grand_total_docs=12 indices=1 prefixes=1
2026-12-30T03:20:55.549756Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:20:55.552623Z [info     ] Archive written (streaming)    messages=4 original_mb=0.00 path=/dev/shm/jtp/full/test_flag_cancel_mid_index_nev0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:55.553575Z [info     ] Chunk exported                 index=graylog_0 messages=4 time_from='2026-07-01 00:00:00'
2026-12-30T03:20:55.555438Z [info     ] Export cancelled by user       job_id=job-1 records_kept=4
2026-12-30T03:20:55.556306Z [info     ] OpenSearch export cancelled    exported=0 job_id=job-1 messages=4 skipped=0
2026-12-30T03:20:55.556596Z [info     ] Completion notification skipped — run was cancelled job_id=job-1
PASSED
tests/test_export_cancel_paths.py::test_the_next_run_resumes_from_the_discarded_hour 2026-12-30T03:20:55.612443Z [info     ] Index sets resolved for export covered=1 prefixes=['graylog'] skipped=[]
2026-12-30T03:20:55.612737Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:20:55.612886Z [info     ] Found indices                  count=2 prefix=graylog
2026-12-30T03:20:55.613009Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:20:55.613427Z [info     ] Index time range               docs=12 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 02:59:59' index=graylog_0
2026-12-30T03:20:55.614530Z [info     ] Export plan built              grand_total_docs=12 indices=1 prefixes=1
2026-12-30T03:20:55.614902Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:20:55.617597Z [info     ] Archive written (streaming)    messages=4 original_mb=0.00 path=/dev/shm/jtp/full/test_the_next_run_resumes_from0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:55.618557Z [info     ] Chunk exported                 index=graylog_0 messages=4 time_from='2026-07-01 00:00:00'
2026-12-30T03:20:55.620088Z [info     ] Export cancelled by user       job_id=job-1 records_kept=4
2026-12-30T03:20:55.620819Z [info     ] OpenSearch export cancelled    exported=0 job_id=job-1 messages=4 skipped=0
2026-12-30T03:20:55.620977Z [info     ] Completion notification skipped — run was cancelled job_id=job-1
2026-12-30T03:20:55.623859Z [info     ] Index sets resolved for export covered=1 prefixes=['graylog'] skipped=[]
2026-12-30T03:20:55.624117Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:20:55.624297Z [info     ] Found indices                  count=2 prefix=graylog
2026-12-30T03:20:55.624474Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:20:55.624894Z [info     ] Index time range               docs=12 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 02:59:59' index=graylog_0
2026-12-30T03:20:55.625590Z [info     ] Export plan built              grand_total_docs=12 indices=1 prefixes=1
2026-12-30T03:20:55.625875Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:20:55.626255Z [info     ] Excluding already-archived ranges from the scan docs_to_export=12 index=graylog_0 ranges_excluded=1
2026-12-30T03:20:55.629143Z [info     ] Archive written (streaming)    messages=6 original_mb=0.00 path=/dev/shm/jtp/full/test_the_next_run_resumes_from0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T010000Z_20260701T020000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:55.629851Z [info     ] Chunk exported                 index=graylog_0 messages=6 time_from='2026-07-01 01:00:00'
2026-12-30T03:20:55.631602Z [info     ] Archive written (streaming)    messages=2 original_mb=0.00 path=/dev/shm/jtp/full/test_the_next_run_resumes_from0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T020000Z_20260701T030000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:55.632258Z [info     ] Chunk exported                 index=graylog_0 messages=2 time_from='2026-07-01 02:00:00'
2026-12-30T03:20:55.632904Z [info     ] OpenSearch export completed    exported=1 job_id=job-2 messages=8 skipped=0
PASSED
tests/test_export_cancel_paths.py::test_callback_cancel_mid_index_ends_cancelled 2026-12-30T03:20:55.699253Z [info     ] Index sets resolved for export covered=1 prefixes=['graylog'] skipped=[]
2026-12-30T03:20:55.699527Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:20:55.699699Z [info     ] Found indices                  count=2 prefix=graylog
2026-12-30T03:20:55.699844Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:20:55.700285Z [info     ] Index time range               docs=12 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 02:59:59' index=graylog_0
2026-12-30T03:20:55.701487Z [info     ] Export plan built              grand_total_docs=12 indices=1 prefixes=1
2026-12-30T03:20:55.701863Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:20:55.704325Z [info     ] Archive written (streaming)    messages=4 original_mb=0.00 path=/dev/shm/jtp/full/test_callback_cancel_mid_index0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:55.705219Z [info     ] Chunk exported                 index=graylog_0 messages=4 time_from='2026-07-01 00:00:00'
2026-12-30T03:20:55.706651Z [info     ] Export cancelled by user       job_id=job-1 records_kept=4
2026-12-30T03:20:55.707375Z [info     ] OpenSearch export cancelled    exported=0 job_id=job-1 messages=4 skipped=0
2026-12-30T03:20:55.707590Z [info     ] Completion notification skipped — run was cancelled job_id=job-1
PASSED
tests/test_export_cancel_paths.py::test_cancel_during_phase_a_count_loop_is_a_cancel_not_a_failure 2026-12-30T03:20:55.771016Z [info     ] Index sets resolved for export covered=1 prefixes=['graylog'] skipped=[]
2026-12-30T03:20:55.771336Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:20:55.771528Z [info     ] Found indices                  count=2 prefix=graylog
2026-12-30T03:20:55.771650Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:20:55.772016Z [info     ] Index time range               docs=12 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 02:59:59' index=graylog_0
2026-12-30T03:20:55.773074Z [info     ] Export plan built              grand_total_docs=12 indices=1 prefixes=1
2026-12-30T03:20:55.773406Z [info     ] Export cancelled by user       job_id=job-1 records_kept=0
2026-12-30T03:20:55.774059Z [info     ] OpenSearch export cancelled    exported=0 job_id=job-1 messages=0 skipped=0
2026-12-30T03:20:55.774277Z [info     ] Completion notification skipped — run was cancelled job_id=job-1
PASSED
tests/test_export_cancel_paths.py::test_a_normal_run_is_unaffected 2026-12-30T03:20:55.834394Z [info     ] Index sets resolved for export covered=1 prefixes=['graylog'] skipped=[]
2026-12-30T03:20:55.834672Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:20:55.834804Z [info     ] Found indices                  count=2 prefix=graylog
2026-12-30T03:20:55.834908Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:20:55.835264Z [info     ] Index time range               docs=12 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 02:59:59' index=graylog_0
2026-12-30T03:20:55.836182Z [info     ] Export plan built              grand_total_docs=12 indices=1 prefixes=1
2026-12-30T03:20:55.836645Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:20:55.838899Z [info     ] Archive written (streaming)    messages=4 original_mb=0.00 path=/dev/shm/jtp/full/test_a_normal_run_is_unaffecte0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:55.839631Z [info     ] Chunk exported                 index=graylog_0 messages=4 time_from='2026-07-01 00:00:00'
2026-12-30T03:20:55.841499Z [info     ] Archive written (streaming)    messages=6 original_mb=0.00 path=/dev/shm/jtp/full/test_a_normal_run_is_unaffecte0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T010000Z_20260701T020000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:55.842062Z [info     ] Chunk exported                 index=graylog_0 messages=6 time_from='2026-07-01 01:00:00'
2026-12-30T03:20:55.843561Z [info     ] Archive written (streaming)    messages=2 original_mb=0.00 path=/dev/shm/jtp/full/test_a_normal_run_is_unaffecte0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T020000Z_20260701T030000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:55.844113Z [info     ] Chunk exported                 index=graylog_0 messages=2 time_from='2026-07-01 02:00:00'
2026-12-30T03:20:55.844703Z [info     ] OpenSearch export completed    exported=1 job_id=job-1 messages=12 skipped=0
PASSED
tests/test_export_cancel_paths.py::test_api_flag_cancel_inside_a_chunk_stops_and_ends_cancelled 2026-12-30T03:20:55.900852Z [info     ] Export started                 chunks=1 job_id=job-api time_from='2026-07-01 00:00:00' time_to='2026-07-01 01:00:00'
2026-12-30T03:20:55.901327Z [info     ] Total records to export        streams=None time_from='2026-07-01 00:00:00' time_to='2026-07-01 01:00:00' total=6
2026-12-30T03:20:55.903586Z [info     ] Export cancelled by user       job_id=job-api records_kept=0
2026-12-30T03:20:55.904226Z [info     ] Export cancelled               chunks_exported=0 chunks_skipped=0 job_id=job-api messages_total=0
2026-12-30T03:20:55.904394Z [info     ] Completion notification skipped — run was cancelled job_id=job-api
PASSED
tests/test_export_cancel_paths.py::test_backpressure_pause_honours_cancel 2026-12-30T03:20:55.911702Z [warning  ] export paused — Graylog backpressure signals=['JVM heap 99%']
2026-12-30T03:20:55.922544Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
2026-12-30T03:20:55.933577Z [info     ] export cancelled during backpressure pause waited_sec=0.02
PASSED
tests/test_export_cancel_paths.py::test_backpressure_emit_reraises_a_cancel_from_the_callback PASSED
tests/test_export_cancel_registry.py::test_registry_round_trip PASSED
tests/test_export_cancel_registry.py::test_unknown_job_is_none_not_an_error PASSED
tests/test_export_cancel_registry.py::test_empty_job_id_is_never_registered PASSED
tests/test_export_cancel_registry.py::test_both_exporters_register_and_release[glogarch.export.exporter-_export_lock] PASSED
tests/test_export_cancel_registry.py::test_both_exporters_register_and_release[glogarch.opensearch.exporter-_os_export_lock] PASSED
tests/test_export_cancel_registry.py::test_cancel_endpoint_signals_the_exporter PASSED
tests/test_export_cancel_registry.py::test_skip_streak_escalates_and_resets PASSED
tests/test_export_cancel_registry.py::test_skip_branch_escalates_and_notifies PASSED
tests/test_export_cancel_registry.py::test_stuck_notification_never_breaks_the_scheduler PASSED
tests/test_export_cancel_reporting.py::test_cancellation_is_told_apart_from_a_failure PASSED
tests/test_export_cancel_reporting.py::test_result_carries_the_partial_count_and_the_cancel_flag PASSED
tests/test_export_cancel_reporting.py::test_a_cancelled_run_is_not_written_as_completed PASSED
tests/test_export_cancel_reporting.py::test_a_normal_run_still_completes_at_100 PASSED
tests/test_export_cancel_reporting.py::test_records_written_before_the_cancel_are_kept_in_the_count PASSED
tests/test_export_cancel_reporting.py::test_the_partial_counter_is_reset_between_indices PASSED
tests/test_export_cancel_reporting.py::test_both_export_modes_apply_the_same_rule[opensearch] PASSED
tests/test_export_cancel_reporting.py::test_both_export_modes_apply_the_same_rule[api] PASSED
tests/test_export_gap_refill.py::test_find_gaps_returns_only_holes_between_archives PASSED
tests/test_export_gap_refill.py::test_find_gaps_ignores_time_before_the_first_archive_and_clips PASSED
tests/test_export_gap_refill.py::test_find_gaps_counts_archives_of_any_stream_and_only_this_server PASSED
tests/test_export_gap_refill.py::test_refill_windows_are_exported_first_in_the_same_job 2026-12-30T03:20:56.308740Z [info     ] Export started                 chunks=3 job_id=j1 time_from='2026-07-01 05:00:00' time_to='2026-07-01 07:00:00'
2026-12-30T03:20:56.309264Z [info     ] Total records to export        streams=None time_from='2026-07-01 05:00:00' time_to='2026-07-01 07:00:00' total=3
2026-12-30T03:20:56.311981Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_refill_windows_are_export0/arch/s1/all/2026/07/01/s1_all_20260701T020000Z_20260701T030000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:56.314669Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_refill_windows_are_export0/arch/s1/all/2026/07/01/s1_all_20260701T050000Z_20260701T060000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:56.317293Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_refill_windows_are_export0/arch/s1/all/2026/07/01/s1_all_20260701T060000Z_20260701T070000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:56.318506Z [info     ] Export completed               chunks_exported=3 chunks_skipped=0 job_id=j1 messages_total=3
PASSED
tests/test_export_gap_refill.py::test_refill_with_no_new_range_still_runs 2026-12-30T03:20:56.373998Z [info     ] Export started                 chunks=1 job_id=j2 time_from='2026-07-01 05:00:00' time_to='2026-07-01 05:00:00'
2026-12-30T03:20:56.374691Z [info     ] Total records to export        streams=None time_from='2026-07-01 05:00:00' time_to='2026-07-01 05:00:00' total=1
2026-12-30T03:20:56.377495Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_refill_with_no_new_range_0/arch/s1/all/2026/07/01/s1_all_20260701T020000Z_20260701T030000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:56.379006Z [info     ] Export completed               chunks_exported=1 chunks_skipped=0 job_id=j2 messages_total=1
PASSED
tests/test_export_gap_refill.py::test_a_failed_chunk_says_what_failed_and_is_refilled_by_the_next_run 2026-12-30T03:20:56.440958Z [info     ] Export started                 chunks=3 job_id=j3 time_from='2026-07-01 00:00:00' time_to='2026-07-01 03:00:00'
2026-12-30T03:20:56.441678Z [info     ] Total records to export        streams=None time_from='2026-07-01 00:00:00' time_to='2026-07-01 03:00:00' total=3
2026-12-30T03:20:56.447156Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_a_failed_chunk_says_what_0/arch/s1/all/2026/07/01/s1_all_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:56.451113Z [error    ] Chunk 2 failed: ReadTimeout    chunk_from='2026-07-01 01:00:00'
2026-12-30T03:20:56.454971Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_a_failed_chunk_says_what_0/arch/s1/all/2026/07/01/s1_all_20260701T020000Z_20260701T030000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:56.456989Z [info     ] Export completed               chunks_exported=2 chunks_skipped=0 job_id=j3 messages_total=2
2026-12-30T03:20:56.460842Z [info     ] Export started                 chunks=1 job_id=j4 time_from='2026-07-01 03:00:00' time_to='2026-07-01 03:00:00'
2026-12-30T03:20:56.461354Z [info     ] Total records to export        streams=None time_from='2026-07-01 03:00:00' time_to='2026-07-01 03:00:00' total=1
2026-12-30T03:20:56.463592Z [info     ] Archive written (streaming)    messages=1 original_mb=0.00 path=/dev/shm/jtp/full/test_a_failed_chunk_says_what_0/arch/s1/all/2026/07/01/s1_all_20260701T010000Z_20260701T020000Z_001.json.gz size_mb=0.00
2026-12-30T03:20:56.464861Z [info     ] Export completed               chunks_exported=1 chunks_skipped=0 job_id=j4 messages_total=1
PASSED
tests/test_export_gap_refill.py::test_exc_text_never_empty PASSED
tests/test_export_gap_refill.py::test_scheduled_api_run_passes_the_holes_behind_the_resume_point 2026-12-30T03:20:56.528601Z [info     ] Scheduled export config        days=180 index_set=None initial_from='2026-07-03 03:20:56.528476' mode=api server=s1 streams=None to='2026-12-30 03:20:56.528476'
2026-12-30T03:20:56.529819Z [info     ] Resume point (API)             resume='2026-12-30 01:00:00' stream=None
2026-12-30T03:20:56.529960Z [info     ] Refilling gaps left by earlier runs gaps=1 windows=['2026-12-29 07:00:00..2026-12-29 08:00:00']
2026-12-30T03:20:56.530075Z [info     ] Scheduled export starting (API) streams=None time_from='2026-12-30 01:00:00' time_to='2026-12-30 03:20:56.528476'
2026-12-30T03:20:56.530301Z [info     ] Scheduled export completed     chunks=0 index_sets_skipped=[] messages=0 skipped=0
PASSED
tests/test_export_gap_refill.py::test_a_hole_reaching_back_past_the_lookback_is_cut_at_its_edge 2026-12-30T03:20:56.589234Z [info     ] Scheduled export config        days=180 index_set=None initial_from='2026-07-03 03:20:56.589115' mode=api server=s1 streams=None to='2026-12-30 03:20:56.589115'
2026-12-30T03:20:56.590644Z [info     ] Resume point (API)             resume='2026-12-30 01:00:00' stream=None
2026-12-30T03:20:56.590887Z [info     ] Refilling gaps left by earlier runs gaps=1 windows=['2026-12-23 03:20:56.589115..2026-12-28 21:00:00']
2026-12-30T03:20:56.591025Z [info     ] Scheduled export starting (API) streams=None time_from='2026-12-30 01:00:00' time_to='2026-12-30 03:20:56.589115'
2026-12-30T03:20:56.591167Z [info     ] Scheduled export completed     chunks=0 index_sets_skipped=[] messages=0 skipped=0
PASSED
tests/test_export_gap_refill.py::test_the_schedule_window_bounds_the_lookback_too 2026-12-30T03:20:56.649784Z [info     ] Scheduled export config        days=1 index_set=None initial_from='2026-12-29 03:20:56.649667' mode=api server=s1 streams=None to='2026-12-30 03:20:56.649667'
2026-12-30T03:20:56.651097Z [info     ] Resume point (API)             resume='2026-12-30 01:00:00' stream=None
2026-12-30T03:20:56.651353Z [info     ] Refilling gaps left by earlier runs gaps=1 windows=['2026-12-29 03:20:56.649667..2026-12-29 17:00:00']
2026-12-30T03:20:56.651499Z [info     ] Scheduled export starting (API) streams=None time_from='2026-12-30 01:00:00' time_to='2026-12-30 03:20:56.649667'
2026-12-30T03:20:56.651637Z [info     ] Scheduled export completed     chunks=0 index_sets_skipped=[] messages=0 skipped=0
PASSED
tests/test_export_gap_refill.py::test_scheduled_api_run_refills_even_when_nothing_new 2026-12-30T03:20:56.712082Z [info     ] Scheduled export config        days=180 index_set=None initial_from='2026-07-03 03:20:56.711966' mode=api server=s1 streams=None to='2026-12-30 03:20:56.711966'
2026-12-30T03:20:56.713472Z [info     ] Resume point (API)             resume='2026-12-30 04:20:56' stream=None
2026-12-30T03:20:56.713690Z [info     ] Refilling gaps left by earlier runs gaps=1 windows=['2026-12-29 22:20:56..2026-12-29 23:20:56']
2026-12-30T03:20:56.713811Z [info     ] Scheduled export starting (API) streams=None time_from='2026-12-30 04:20:56' time_to='2026-12-30 03:20:56.711966'
2026-12-30T03:20:56.713943Z [info     ] Scheduled export completed     chunks=0 index_sets_skipped=[] messages=0 skipped=0
PASSED
tests/test_export_gap_refill.py::test_gap_refill_off_keeps_the_old_behaviour 2026-12-30T03:20:56.773523Z [info     ] Scheduled export config        days=180 index_set=None initial_from='2026-07-03 03:20:56.773398' mode=api server=s1 streams=None to='2026-12-30 03:20:56.773398'
2026-12-30T03:20:56.774584Z [info     ] Resume point (API)             resume='2026-12-30 01:00:00' stream=None
2026-12-30T03:20:56.774824Z [info     ] Scheduled export starting (API) streams=None time_from='2026-12-30 01:00:00' time_to='2026-12-30 03:20:56.773398'
2026-12-30T03:20:56.775039Z [info     ] Scheduled export completed     chunks=0 index_sets_skipped=[] messages=0 skipped=0
PASSED
tests/test_export_gap_refill.py::test_no_holes_means_the_same_call_as_before 2026-12-30T03:20:56.848898Z [info     ] Scheduled export config        days=180 index_set=None initial_from='2026-07-03 03:20:56.848767' mode=api server=s1 streams=None to='2026-12-30 03:20:56.848767'
2026-12-30T03:20:56.850257Z [info     ] Resume point (API)             resume='2026-12-30 01:00:00' stream=None
2026-12-30T03:20:56.850512Z [info     ] Scheduled export starting (API) streams=None time_from='2026-12-30 01:00:00' time_to='2026-12-30 03:20:56.848767'
2026-12-30T03:20:56.850703Z [info     ] Scheduled export completed     chunks=0 index_sets_skipped=[] messages=0 skipped=0
PASSED
tests/test_export_gap_refill.py::test_run_now_uses_the_same_plan_and_refills 2026-12-30T03:20:57.508300Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_run_now_uses_the_same_pla0/config.yaml database=/dev/shm/jtp/full/test_run_now_uses_the_same_pla0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:20:57.511025Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:20:57.512107Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:20:57.513262Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:20:57.514995Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:20:57.515863Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:20:57.516420Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:20:57.520816Z [info     ] Scheduler started
2026-12-30T03:20:57.522432Z [info     ] Archive coverage               days=30 gaps=1 servers=1
2026-12-30T03:20:57.610452Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:20:57.612285Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:20:57.724057Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:20:57.808640Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:20:58.018714Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:20:58.022754Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:20:58.054456Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=exp type=export
2026-12-30T03:20:58.054871Z [info     ] Audit                          action=schedule_saved detail='name=exp cron=0 3 * * *' ip=testclient user=localadmin
2026-12-30T03:20:58.077875Z [info     ] Audit                          action=schedule_run_now detail='exp mode=api job=4cdd2f9a-29f0-493e-a7fa-7c639747d30e' ip=testclient user=localadmin
2026-12-30T03:20:58.192980Z [info     ] API Audit listener stopped
2026-12-30T03:20:58.194079Z [info     ] Scheduler stopped
PASSED
tests/test_export_pagination.py::test_deep_pagination_no_same_ms_loss_or_dup 2026-12-30T03:20:58.209949Z [info     ] Total messages to fetch        total=6
2026-12-30T03:20:58.211049Z [info     ] Advancing time window for deep pagination carry=1 fetched_so_far=4 new_from='2024-01-01 00:00:00.003000' old_from='2024-01-01 00:00:00'
PASSED
tests/test_export_pagination.py::test_deep_pagination_multiple_windows 2026-12-30T03:20:58.216907Z [info     ] Total messages to fetch        total=30
2026-12-30T03:20:58.218728Z [info     ] Advancing time window for deep pagination carry=1 fetched_so_far=6 new_from='2024-01-01 00:00:00.005000' old_from='2024-01-01 00:00:00'
2026-12-30T03:20:58.220379Z [info     ] Advancing time window for deep pagination carry=1 fetched_so_far=11 new_from='2024-01-01 00:00:00.010000' old_from='2024-01-01 00:00:00.005000'
2026-12-30T03:20:58.221992Z [info     ] Advancing time window for deep pagination carry=1 fetched_so_far=16 new_from='2024-01-01 00:00:00.015000' old_from='2024-01-01 00:00:00.010000'
2026-12-30T03:20:58.227212Z [info     ] Advancing time window for deep pagination carry=1 fetched_so_far=21 new_from='2024-01-01 00:00:00.020000' old_from='2024-01-01 00:00:00.015000'
2026-12-30T03:20:58.232319Z [info     ] Advancing time window for deep pagination carry=1 fetched_so_far=26 new_from='2024-01-01 00:00:00.025000' old_from='2024-01-01 00:00:00.020000'
PASSED
tests/test_export_pagination.py::test_pagination_raises_on_unsplittable_ms 2026-12-30T03:20:58.246251Z [info     ] Total messages to fetch        total=10
2026-12-30T03:20:58.248968Z [warning  ] Single-millisecond overflow during API export: more than 4 messages share 2024-01-01T00:00:00.000Z; Graylog's REST API cannot page past it. Kept the first 4, skipping the rest of this millisecond and continuing. Re-run this window in OpenSearch Direct mode to capture them all.
PASSED
tests/test_export_pagination.py::test_overflow_ms_does_not_lose_messages_after_it 2026-12-30T03:20:58.264698Z [info     ] Total messages to fetch        total=12
2026-12-30T03:20:58.267705Z [warning  ] Single-millisecond overflow during API export: more than 4 messages share 2024-01-01T00:00:00.000Z; Graylog's REST API cannot page past it. Kept the first 4, skipping the rest of this millisecond and continuing. Re-run this window in OpenSearch Direct mode to capture them all.
PASSED
tests/test_export_pagination.py::test_fmt_ts_millisecond_precision PASSED
tests/test_export_pagination.py::test_parse_timestamp_robust_fallback PASSED
tests/test_export_pagination.py::test_transient_5xx_fails_over_to_next_host 2026-12-30T03:20:58.326480Z [warning  ] Transient error, retrying      host=http://host0:9200 retry=1 status=503 wait=1
2026-12-30T03:20:58.339452Z [warning  ] Transient error, retrying      host=http://host0:9200 retry=2 status=503 wait=2
2026-12-30T03:20:58.341799Z [warning  ] Transient errors exhausted, failing over to next host host=http://host0:9200 status=503
2026-12-30T03:20:58.344292Z [info     ] Failover to host               host=http://host1:9200
PASSED
tests/test_export_pagination.py::test_all_hosts_transient_raises 2026-12-30T03:20:58.362968Z [warning  ] Transient error, retrying      host=http://host0:9200 retry=1 status=503 wait=1
2026-12-30T03:20:58.367677Z [warning  ] Transient error, retrying      host=http://host0:9200 retry=2 status=503 wait=2
2026-12-30T03:20:58.370018Z [warning  ] Transient errors exhausted, failing over to next host host=http://host0:9200 status=503
2026-12-30T03:20:58.371237Z [warning  ] Transient error, retrying      host=http://host1:9200 retry=1 status=503 wait=1
2026-12-30T03:20:58.371583Z [warning  ] Transient error, retrying      host=http://host1:9200 retry=2 status=503 wait=2
2026-12-30T03:20:58.371801Z [warning  ] Transient errors exhausted, failing over to next host host=http://host1:9200 status=503
PASSED
tests/test_export_pagination.py::test_non_transient_4xx_raises_immediately PASSED
tests/test_export_pagination.py::test_scan_never_terminates_on_a_stale_count PASSED
tests/test_export_pagination.py::test_rate_limiter_does_not_hold_lock_across_sleep PASSED
tests/test_export_pagination.py::test_rate_limiter_acquire_allows_burst PASSED
tests/test_export_progress_denominator.py::test_export_index_never_rebinds_the_jobwide_denominator PASSED
tests/test_export_progress_denominator.py::test_plan_phase_sets_the_denominator_exactly_once PASSED
tests/test_export_progress_denominator.py::test_progress_pct_is_derived_from_the_same_pair PASSED
tests/test_export_skip_archived.py::test_contiguous_ranges_are_merged PASSED
tests/test_export_skip_archived.py::test_gaps_are_preserved PASSED
tests/test_export_skip_archived.py::test_sister_index_of_same_prefix_does_not_cover PASSED
tests/test_export_skip_archived.py::test_api_all_streams_archive_covers PASSED
tests/test_export_skip_archived.py::test_stream_filtered_archive_does_not_cover PASSED
tests/test_export_skip_archived.py::test_other_server_is_not_counted PASSED
tests/test_export_skip_archived.py::test_exporter_filters_at_query_level PASSED
tests/test_export_skip_archived.py::test_range_filter_declares_the_graylog_date_format PASSED
tests/test_export_skip_archived.py::test_zero_remaining_skips_the_scan PASSED
tests/test_export_skip_archived.py::test_new_index_set_is_cycled_so_graylog_provisions_it PASSED
tests/test_export_skip_archived.py::test_bulk_waits_for_the_deflector_instead_of_failing_instantly PASSED
tests/test_export_skip_archived.py::test_no_fuzzy_coverage_threshold_skips_a_whole_index PASSED
tests/test_export_skip_archived.py::test_chunk_dedup_and_query_filter_use_the_same_ranges PASSED
tests/test_external_review_139.py::test_restricted_tools PASSED
tests/test_external_review_139.py::test_readonly_routes PASSED
tests/test_external_review_139.py::test_cache_ownership PASSED
tests/test_external_review_139.py::test_denied_empty PASSED
tests/test_external_review_139.py::test_counts[correct] PASSED
tests/test_external_review_139.py::test_counts[missing] PASSED
tests/test_external_review_139.py::test_counts[wrong] PASSED
tests/test_external_review_139.py::test_counts[error] PASSED
tests/test_external_review_139.py::test_count_scope[normal] PASSED
tests/test_external_review_139.py::test_count_scope[missing] PASSED
tests/test_external_review_139.py::test_count_scope[limit] PASSED
tests/test_external_review_139.py::test_streams[2] 2026-12-30T03:20:59.390112Z [info     ] Unique total not counted       error='[Errno -2] Name or service not known'
PASSED
tests/test_external_review_139.py::test_streams[21] 2026-12-30T03:20:59.550473Z [info     ] Unique total not counted       error='[Errno -2] Name or service not known'
PASSED
tests/test_external_review_139.py::test_stream_summary 2026-12-30T03:20:59.675984Z [info     ] Unique total not counted       error='[Errno -2] Name or service not known'
PASSED
tests/test_external_review_139.py::test_schedule[ok] 2026-12-30T03:20:59.705537Z [info     ] Scheduled question started     conversation=<MagicMock name='mock.ai_create_conversation()' id='140701848052128'> schedule=demo source=scheduled
2026-12-30T03:20:59.706048Z [info     ] Scheduled question finished    conversation=<MagicMock name='mock.ai_create_conversation()' id='140701848052128'> mailed=0 notified=1 pdf=None schedule=demo
PASSED
tests/test_external_review_139.py::test_schedule[missing_model] 2026-12-30T03:20:59.726871Z [warning  ] Scheduled question failed      error='LLM server retired is no longer configured' schedule=demo
PASSED
tests/test_external_review_139.py::test_schedule[truncated] 2026-12-30T03:20:59.830005Z [info     ] Scheduled question started     conversation=<MagicMock name='mock.ai_create_conversation()' id='140701808159104'> schedule=demo source=scheduled
2026-12-30T03:20:59.905844Z [warning  ] Scheduled question answer not checked conversation=<MagicMock name='mock.ai_create_conversation()' id='140701808159104'> problems='The answer was cut off' schedule=demo
PASSED
tests/test_external_review_139.py::test_schedule[failed] 2026-12-30T03:20:59.923875Z [info     ] Scheduled question started     conversation=<MagicMock name='mock.ai_create_conversation()' id='140701847795264'> schedule=demo source=scheduled
2026-12-30T03:21:00.012231Z [warning  ] Scheduled question answer not checked conversation=<MagicMock name='mock.ai_create_conversation()' id='140701847795264'> problems='The answer ended with an error: failed; Every Graylog query of the answer failed' schedule=demo
PASSED
tests/test_external_review_139.py::test_schedule[no_calls] 2026-12-30T03:21:00.032098Z [info     ] Scheduled question started     conversation=<MagicMock name='mock.ai_create_conversation()' id='140701807694592'> schedule=demo source=scheduled
2026-12-30T03:21:00.157617Z [warning  ] Scheduled question answer not checked conversation=<MagicMock name='mock.ai_create_conversation()' id='140701807694592'> problems='The answer was written without querying Graylog' schedule=demo
PASSED
tests/test_external_review_139.py::test_schedule[tool_error] 2026-12-30T03:21:00.185627Z [info     ] Scheduled question started     conversation=<MagicMock name='mock.ai_create_conversation()' id='140701807552320'> schedule=demo source=scheduled
2026-12-30T03:21:00.296532Z [warning  ] Scheduled question answer not checked conversation=<MagicMock name='mock.ai_create_conversation()' id='140701807552320'> problems='Every Graylog query of the answer failed' schedule=demo
PASSED
tests/test_external_review_139.py::test_risk[low] PASSED
tests/test_external_review_139.py::test_risk[incomplete] PASSED
tests/test_external_review_139.py::test_conversation_owner PASSED
tests/test_external_review_139.py::test_missing_graylog_target 2026-12-30T03:21:00.411651Z [warning  ] Incident AI analysis failed    error='Graylog server no-longer-configured is no longer configured' incident=1
PASSED
tests/test_external_review_139.py::test_ipam_history_external PASSED
tests/test_external_review_139.py::test_schedule_target_absent 2026-12-30T03:21:01.211617Z [warning  ] Scheduled question failed      error='Graylog server retired is no longer configured' schedule=demo
PASSED
tests/test_external_review_139.py::test_anonymous_count_denied PASSED
tests/test_external_review_139.py::test_unknown_ip PASSED
tests/test_external_review_139.py::test_non_json_verdict PASSED
tests/test_external_review_139.py::test_ipam_summary_external 2026-12-30T03:21:01.403716Z [warning  ] Summary text failed; the report keeps the charts error=offline
PASSED
tests/test_external_review_139.py::test_ai_missing_server PASSED
tests/test_external_review_139.py::test_actual_http_shape PASSED
tests/test_external_review_139.py::test_disabled_schedule PASSED
tests/test_external_review_139.py::test_multi_stream_newest 2026-12-30T03:21:01.571187Z [info     ] Unique total not counted       error='[Errno -2] Name or service not known'
PASSED
tests/test_external_review_139.py::test_risk_neutral PASSED
tests/test_external_review_139.py::test_alert_invalid_operator PASSED
tests/test_external_review_139.py::test_dashboard_range PASSED
tests/test_external_review_139.py::test_dashboard_empty PASSED
tests/test_external_review_139.py::test_ipam_tools_removed PASSED
tests/test_external_review_139.py::test_login_scope_changes PASSED
tests/test_fast_paths_equivalence.py::test_fixed_parser_never_disagrees_with_strptime[formats0] PASSED
tests/test_fast_paths_equivalence.py::test_fixed_parser_never_disagrees_with_strptime[formats1] PASSED
tests/test_fast_paths_equivalence.py::test_fixed_parser_takes_the_two_real_archive_shapes PASSED
tests/test_fast_paths_equivalence.py::test_gelf_timestamp_identical_to_the_old_parser PASSED
tests/test_fast_paths_equivalence.py::test_os_parse_ts_identical_to_the_old_parser PASSED
tests/test_fast_paths_equivalence.py::test_field_types_identical_to_isinstance_chain PASSED
tests/test_fast_paths_equivalence.py::test_reused_encoder_writes_the_same_bytes PASSED
tests/test_fast_paths_equivalence.py::test_gelf_send_delivers_every_message 2026-12-30T03:21:04.438448Z [info     ] GELF TCP connected             host=127.0.0.1 port=39039
2026-12-30T03:21:04.692584Z [info     ] GELF TCP disconnected          messages_sent=5000
PASSED
tests/test_fast_paths_equivalence.py::test_gelf_closed_connection_is_detected_not_silently_dropped 2026-12-30T03:21:04.911513Z [info     ] GELF TCP connected             host=127.0.0.1 port=42495
PASSED
tests/test_fast_paths_equivalence.py::test_gelf_reset_by_the_target_is_noticed_and_counted 2026-12-30T03:21:04.939465Z [info     ] GELF TCP connected             host=127.0.0.1 port=33469
2026-12-30T03:21:05.701969Z [error    ] Failed to send GELF message    error='[Errno 104] Connection reset by peer' sent=3003
2026-12-30T03:21:05.702430Z [info     ] GELF TCP disconnected          messages_sent=3003
2026-12-30T03:21:05.706278Z [info     ] GELF TCP connected             host=127.0.0.1 port=33469
2026-12-30T03:21:05.706801Z [warning  ] GELF connection lost and re-established; messages in transit at that moment may not have reached the target reconnects=1 sent=3004
2026-12-30T03:21:07.188117Z [info     ] GELF TCP disconnected          messages_sent=12000
PASSED
tests/test_fast_paths_equivalence.py::test_import_without_reconnect_is_verified 2026-12-30T03:21:07.777077Z [info     ] Import started                 archives=1 job_id=j1 total_messages=40
2026-12-30T03:21:07.777374Z [info     ] Preflight passed               duration=0.0s fields=0 fixed=0 rotated=False
2026-12-30T03:21:07.780156Z [info     ] Reconciliation OK: 0 indexer failures — all messages verified at destination failures_after=0 failures_before=0 indexed=40 sent=40
2026-12-30T03:21:07.781131Z [info     ] Import completed               archives=1 job_id=j1 messages=40
PASSED
tests/test_fast_paths_equivalence.py::test_import_with_a_gelf_reconnect_is_not_called_verified 2026-12-30T03:21:07.857935Z [info     ] Import started                 archives=1 job_id=j1 total_messages=40
2026-12-30T03:21:07.858391Z [info     ] Preflight passed               duration=0.0s fields=0 fixed=0 rotated=False
2026-12-30T03:21:07.861434Z [warning  ] The GELF connection to the target was lost 1 time(s) and re-established during this import. Messages that were in transit at that moment may not have reached Graylog, and TCP cannot tell which, so this run is NOT verified even with 0 indexer failures. Check the message count in Graylog for this time range, or re-import with Bulk mode (it de-duplicates by message id). reconnects=1
2026-12-30T03:21:07.862362Z [info     ] Import completed               archives=1 job_id=j1 messages=40
PASSED
tests/test_field_schema.py::test_plain_json_passthrough PASSED
tests/test_field_schema.py::test_zlib_roundtrip PASSED
tests/test_field_schema.py::test_decompress_none PASSED
tests/test_field_schema.py::test_decompress_corrupted PASSED
tests/test_field_schema.py::test_decompress_plain_json PASSED
tests/test_field_schema.py::test_db_field_schema_store_and_read PASSED
tests/test_form_fields.py::test_the_setup_wizard_can_set_a_custom_archive_path 2026-12-30T03:21:10.089194Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:10.090965Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:10.143083Z [info     ] Audit                          action=archive_path_changed detail='/data/graylog-archives → /dev/shm/jtp/full/test_the_setup_wizard_can_set_0/arch-path' ip=testclient user=localadmin
2026-12-30T03:21:10.161772Z [info     ] Audit                          action=archive_path_changed detail='/dev/shm/jtp/full/test_the_setup_wizard_can_set_0/arch-path → /dev/shm/jtp/full/test_the_setup_wizard_can_set_0/arch-base_path' ip=testclient user=localadmin
PASSED
tests/test_form_fields.py::test_switching_a_server_to_username_and_password_drops_the_token 2026-12-30T03:21:10.749906Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:10.751010Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:10.798688Z [info     ] Audit                          action=config_server_saved detail='server=s1 url=http://127.0.0.1:1' ip=testclient user=localadmin
2026-12-30T03:21:10.833916Z [info     ] Audit                          action=config_server_saved detail='server=s1 url=http://127.0.0.1:1' ip=testclient user=localadmin
2026-12-30T03:21:10.848096Z [info     ] Audit                          action=config_server_saved detail='server=s2 url=http://127.0.0.1:2' ip=testclient user=localadmin
2026-12-30T03:21:10.900365Z [info     ] Audit                          action=config_server_saved detail='server=s1 url=http://127.0.0.1:1' ip=testclient user=localadmin
2026-12-30T03:21:10.931724Z [info     ] Audit                          action=config_server_saved detail='server=s1 url=http://127.0.0.1:1' ip=testclient user=localadmin
PASSED
tests/test_form_fields.py::test_a_schedule_can_go_back_to_the_default_server 2026-12-30T03:21:11.451884Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:11.452934Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:11.494351Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=nightly type=export
2026-12-30T03:21:11.494713Z [info     ] Audit                          action=schedule_saved detail='name=nightly cron=0 3 * * *' ip=testclient user=localadmin
2026-12-30T03:21:11.511156Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=nightly type=export
2026-12-30T03:21:11.511579Z [info     ] Audit                          action=schedule_saved detail='name=nightly cron=0 3 * * *' ip=testclient user=localadmin
2026-12-30T03:21:11.530639Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=nightly type=export
2026-12-30T03:21:11.530971Z [info     ] Audit                          action=schedule_saved detail='name=nightly cron=0 3 * * *' ip=testclient user=localadmin
PASSED
tests/test_form_fields.py::test_typed_import_credentials_win_over_the_saved_token PASSED
tests/test_form_fields.py::test_stored_import_secrets_go_only_to_the_stored_url PASSED
tests/test_form_fields.py::test_saving_import_defaults_follows_the_same_rule 2026-12-30T03:21:12.356974Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:12.357971Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:12.416073Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://192.0.2.5:9000 host=localhost' ip=testclient user=localadmin
2026-12-30T03:21:12.446963Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://192.0.2.5:9000 host=localhost' ip=testclient user=localadmin
2026-12-30T03:21:12.467147Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://192.0.2.5:9000 host=localhost' ip=testclient user=localadmin
2026-12-30T03:21:12.492497Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://192.0.2.5:9000 host=localhost' ip=testclient user=localadmin
2026-12-30T03:21:12.511783Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://198.51.100.7:9000 host=localhost' ip=testclient user=localadmin
PASSED
tests/test_form_fields.py::test_every_target_endpoint_uses_the_one_rule PASSED
tests/test_form_fields.py::test_the_security_notification_switch_is_on_the_form 2026-12-30T03:21:13.676704Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:13.677492Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:13.817712Z [info     ] Audit                          action=notify_config_saved detail='Notification settings updated' ip=testclient user=localadmin
PASSED
tests/test_form_fields.py::test_manual_os_export_sends_recent_n_only_when_lowered PASSED
tests/test_form_fields.py::test_an_empty_security_number_box_keeps_the_stored_value PASSED
tests/test_form_fields.py::test_a_manual_export_of_an_unknown_server_is_refused 2026-12-30T03:21:14.580102Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:14.581026Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_gelf_cancel_midbatch.py::test_send_batch_stops_mid_batch_on_cancel PASSED
tests/test_gelf_cancel_midbatch.py::test_send_batch_cancel_after_some_messages PASSED
tests/test_gelf_cancel_midbatch.py::test_send_batch_without_cancel_check_sends_all PASSED
tests/test_gelf_cancel_midbatch.py::test_importer_passes_cancel_check_to_sender PASSED
tests/test_gl_dashboard_layout.py::test_every_row_is_full_without_overlap_and_of_one_height PASSED
tests/test_gl_dashboard_layout.py::test_numbers_come_first_side_by_side_and_short PASSED
tests/test_gl_dashboard_layout.py::test_halves_pair_past_a_wide_table_and_wide_ones_take_the_page PASSED
tests/test_gl_dashboard_layout.py::test_a_lone_half_and_many_numbers_still_fill_their_rows PASSED
tests/test_gl_dashboard_layout.py::test_titles_name_at_most_two_metrics PASSED
tests/test_gl_dashboard_layout.py::test_a_step_that_found_nothing_starts_unticked_on_a_dashboard PASSED
tests/test_graph_extremes.py::test_every_case_was_drawn PASSED
tests/test_graph_extremes.py::test_no_attribute_is_nan_infinite_or_undefined PASSED
tests/test_graph_extremes.py::test_no_shape_has_a_negative_size PASSED
tests/test_graph_extremes.py::test_every_node_has_one_card_and_no_two_cards_overlap PASSED
tests/test_graph_extremes.py::test_the_starting_view_has_a_size PASSED
tests/test_graylog_error_detail.py::test_error_detail_extracts_graylog_message PASSED
tests/test_graylog_error_detail.py::test_error_detail_falls_back_to_text_body PASSED
tests/test_graylog_error_detail.py::test_error_detail_handles_empty_body PASSED
tests/test_graylog_flush.py::test_flush_cycles_and_rebuilds_never_deletes 2026-12-30T03:21:15.836640Z [info     ] graylog flush done             actions=['cycle_deflector:ok', 'rebuild_index_ranges:ok'] ok=True
PASSED
tests/test_graylog_flush.py::test_flush_global_deflector_fallback_when_no_index_set 2026-12-30T03:21:15.847497Z [info     ] graylog flush done             actions=['cycle_deflector:ok', 'rebuild_index_ranges:ok'] ok=True
PASSED
tests/test_graylog_flush.py::test_flush_reports_action_error_without_raising 2026-12-30T03:21:15.858416Z [info     ] graylog flush done             actions=['cycle_deflector:error', 'rebuild_index_ranges:ok'] ok=False
PASSED
tests/test_graylog_flush.py::test_snapshot_unreachable_returns_empty_not_raise 2026-12-30T03:21:15.865600Z [warning  ] flush snapshot failed          error=unreachable
PASSED
tests/test_halfwidth_slash.py::test_no_fullwidth_slash PASSED
tests/test_health_endpoint.py::test_health_response_structure PASSED
tests/test_health_endpoint.py::test_health_not_behind_auth PASSED
tests/test_health_guard.py::test_rising_tracker_detects_sustained_climb PASSED
tests/test_health_guard.py::test_rising_tracker_ignores_flat_and_falling PASSED
tests/test_health_guard.py::test_rising_tracker_respects_min_delta PASSED
tests/test_health_guard.py::test_tripped_failsafe_on_unreachable PASSED
tests/test_health_guard.py::test_heap_hard_tier_trips_immediately 2026-12-30T03:21:15.935592Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
PASSED
tests/test_health_guard.py::test_heap_soft_tier_needs_sustained 2026-12-30T03:21:15.946559Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
PASSED
tests/test_health_guard.py::test_heap_soft_streak_resets_on_dip 2026-12-30T03:21:15.950306Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
PASSED
tests/test_health_guard.py::test_tripped_on_rising_journal 2026-12-30T03:21:15.954364Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
PASSED
tests/test_health_guard.py::test_pause_then_resume 2026-12-30T03:21:15.959444Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
2026-12-30T03:21:15.959829Z [warning  ] export paused — Graylog backpressure signals=['JVM heap 95% (over the hard limit 90%)']
2026-12-30T03:21:15.960080Z [info     ] export resumed — backpressure cleared waited_sec=1
PASSED
tests/test_health_guard.py::test_pause_times_out_and_raises 2026-12-30T03:21:15.977252Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
2026-12-30T03:21:15.977657Z [warning  ] export paused — Graylog backpressure signals=['JVM heap 99% (over the hard limit 90%)']
2026-12-30T03:21:15.977882Z [error    ] export stopped — backpressure did not clear signals=['JVM heap 99% (over the hard limit 90%)'] waited_sec=60
PASSED
tests/test_health_guard_gc.py::test_healthy_sawtooth_never_pauses_on_gc_signal 2026-12-30T03:21:15.983838Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_same_sawtooth_did_pause_on_used_percent 2026-12-30T03:21:15.987827Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
PASSED
tests/test_health_guard_gc.py::test_full_gc_trips_immediately 2026-12-30T03:21:15.995679Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_heap_full_right_after_gc_trips_on_first_reading 2026-12-30T03:21:15.999832Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_heap_exhausting_load_trips 2026-12-30T03:21:16.003928Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_gc_time_share_must_be_sustained 2026-12-30T03:21:16.008289Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_graylog_restart_resets_counters_without_tripping 2026-12-30T03:21:16.012734Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_missing_gc_metrics_fall_back_to_used_percent 2026-12-30T03:21:16.017365Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
PASSED
tests/test_health_guard_gc.py::test_gc_mode_still_watches_journal_and_buffers 2026-12-30T03:21:16.021242Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_pause_on_full_gc_resumes_once_collections_stop 2026-12-30T03:21:16.025744Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.027432Z [warning  ] export paused — Graylog backpressure signals=['1 full garbage collection(s) in the last 15s (Graylog heap exhausted)']
2026-12-30T03:21:16.027726Z [info     ] export resumed — backpressure cleared waited_sec=15
PASSED
tests/test_health_guard_gc.py::test_gc_signals_from_a_real_g1_response PASSED
tests/test_health_guard_gc.py::test_gc_signals_parallel_gc_uses_the_old_pool_max PASSED
tests/test_health_guard_gc.py::test_gc_signals_absent_means_none PASSED
tests/test_health_guard_gc.py::test_get_health_requests_the_gc_metrics PASSED
tests/test_health_guard_gc.py::test_pace_delay_rises_with_heap_after_gc[40-0.0] 2026-12-30T03:21:16.053532Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_pace_delay_rises_with_heap_after_gc[70-0.0] 2026-12-30T03:21:16.058751Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
PASSED
tests/test_health_guard_gc.py::test_pace_delay_rises_with_heap_after_gc[80-2.5] 2026-12-30T03:21:16.066381Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.066701Z [info     ] export pacing adjusted         delay_per_page_sec=2.5 heap_after_gc_pct=80
PASSED
tests/test_health_guard_gc.py::test_pace_delay_rises_with_heap_after_gc[85-3.75] 2026-12-30T03:21:16.070808Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.071066Z [info     ] export pacing adjusted         delay_per_page_sec=3.75 heap_after_gc_pct=85
PASSED
tests/test_health_guard_gc.py::test_pace_delay_rises_with_heap_after_gc[95-5.0] 2026-12-30T03:21:16.075170Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.075495Z [info     ] export pacing adjusted         delay_per_page_sec=5.0 heap_after_gc_pct=95
PASSED
tests/test_health_guard_gc.py::test_no_pacing_without_gc_metrics_or_for_opensearch_direct 2026-12-30T03:21:16.079543Z [info     ] Graylog heap pressure judged from heap used % heap_signal=used
PASSED
tests/test_health_guard_gc.py::test_pacing_relaxes_when_heap_recovers 2026-12-30T03:21:16.083988Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.084283Z [info     ] export pacing adjusted         delay_per_page_sec=4.0 heap_after_gc_pct=86
2026-12-30T03:21:16.084514Z [info     ] export pacing adjusted         delay_per_page_sec=0.0 heap_after_gc_pct=60
PASSED
tests/test_health_guard_gc.py::test_checkpoint_applies_the_pace_between_pages 2026-12-30T03:21:16.090002Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.090376Z [info     ] export pacing adjusted         delay_per_page_sec=2.5 heap_after_gc_pct=80
PASSED
tests/test_health_guard_gc.py::test_heap_bound_pause_releases_expired_searches_and_resumes 2026-12-30T03:21:16.097885Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.098244Z [info     ] export pacing adjusted         delay_per_page_sec=5.0 heap_after_gc_pct=92.0
2026-12-30T03:21:16.098500Z [warning  ] export paused — Graylog backpressure signals=['JVM heap 92% still in use right after garbage collection (limit 90%)']
2026-12-30T03:21:16.099314Z [info     ] asked Graylog to release expired search results searches=8 waited_sec=315
2026-12-30T03:21:16.099657Z [info     ] export resumed — backpressure cleared waited_sec=315
PASSED
tests/test_health_guard_gc.py::test_release_is_repeated_at_most_once_a_minute 2026-12-30T03:21:16.105478Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.105834Z [warning  ] export paused — Graylog backpressure signals=['JVM heap 92% still in use right after garbage collection (limit 90%)']
2026-12-30T03:21:16.107006Z [info     ] asked Graylog to release expired search results searches=8 waited_sec=315
2026-12-30T03:21:16.107394Z [info     ] asked Graylog to release expired search results searches=8 waited_sec=375
2026-12-30T03:21:16.107746Z [info     ] asked Graylog to release expired search results searches=8 waited_sec=435
2026-12-30T03:21:16.108064Z [info     ] asked Graylog to release expired search results searches=8 waited_sec=495
2026-12-30T03:21:16.108385Z [info     ] asked Graylog to release expired search results searches=8 waited_sec=555
2026-12-30T03:21:16.108724Z [error    ] export stopped — backpressure did not clear signals=['JVM heap 92% still in use right after garbage collection (limit 90%)'] waited_sec=600
PASSED
tests/test_health_guard_gc.py::test_journal_pause_does_not_send_searches 2026-12-30T03:21:16.114080Z [info     ] Graylog heap pressure judged from garbage-collector metrics heap_signal=gc
2026-12-30T03:21:16.115261Z [warning  ] export paused — Graylog backpressure signals=['disk journal backlog rising (1,000)']
2026-12-30T03:21:16.117302Z [error    ] export stopped — backpressure did not clear signals=['disk journal backlog rising (1,000)'] waited_sec=600
PASSED
tests/test_health_guard_gc.py::test_release_expired_searches_sends_small_searches PASSED
tests/test_health_guard_gc.py::test_release_expired_searches_stops_on_error 2026-12-30T03:21:16.129494Z [warning  ] Search to release Graylog's expired search results failed error='connection refused'
PASSED
tests/test_health_guard_gc.py::test_api_exporter_paces_and_opensearch_exporter_does_not PASSED
tests/test_health_schedule_registration.py::test_health_compares_enabled_schedules_against_registered_jobs PASSED
tests/test_health_schedule_registration.py::test_unregistered_schedule_makes_health_unhealthy PASSED
tests/test_health_schedule_registration.py::test_upgrade_script_fails_when_schedules_are_not_registered PASSED
tests/test_i18n_ja.py::test_ja_has_exactly_the_english_keys PASSED
tests/test_i18n_ja.py::test_ja_keeps_every_placeholder PASSED
tests/test_i18n_ja.py::test_ja_keeps_html_markup PASSED
tests/test_i18n_ja.py::test_ja_is_japanese_not_copied_chinese PASSED
tests/test_i18n_ja.py::test_ja_uses_fullwidth_punctuation PASSED
tests/test_i18n_ja.py::test_every_page_switcher_offers_every_language PASSED
tests/test_i18n_ja.py::test_notification_language_offers_japanese PASSED
tests/test_i18n_ja.py::test_cron_label_in_japanese[*/15 * * * *-15\u5206\u3054\u3068] PASSED
tests/test_i18n_ja.py::test_cron_label_in_japanese[0 */6 * * *-6\u6642\u9593\u3054\u3068] PASSED
tests/test_i18n_ja.py::test_cron_label_in_japanese[0 3 * * *-\u6bce\u65e5 03:00] PASSED
tests/test_i18n_ja.py::test_cron_label_in_japanese[0 3 * * 6-\u6bce\u9031\u571f\u66dc 03:00] PASSED
tests/test_i18n_ja.py::test_cron_label_in_japanese[0 5 * * 1-5-\u6bce\u9031\u6708\u66dc\u301c\u91d1\u66dc 05:00] PASSED
tests/test_i18n_ja.py::test_cron_label_in_japanese[0 5 1 * *-\u6bce\u67081\u65e5 05:00] PASSED
tests/test_i18n_ja.py::test_cron_label_in_japanese[0 3 1-7 * 6-\u6bce\u67081\u301c7\u65e5\u304b\u3064\u571f\u66dc 03:00] PASSED
tests/test_i18n_repeated_placeholders.py::test_a_repeated_placeholder_is_filled_everywhere PASSED
tests/test_i18n_unique_keys.py::test_no_key_twice_in_a_language_block PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[user_name-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[TargetUserName-True-target] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[SubjectUserName-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[user_lookup-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[affecteduser_lookup-True-target] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[vendor_sudo_target_user-True-target] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[account-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[Target_Account-True-target] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[ldap_uid-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[remote_user-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[vendor_mail_to-True-target] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[src_user-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[dst_user-True-target] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[upn-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[http_user_agent-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[actor_ip-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[user_id-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[LogonGuid-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[vendor_mail_subject-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[vendor_mail_from_domain-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[conn_from_city_name-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[syscheck_uid_after-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[message-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[LoggedPagesQueuedToDiskSamples-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[UserDiskReads-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[UserIndexWrites-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[PackageDisplayName-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[IsSpecialUserProfile-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[TotalPagesYetToWrite-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[MessageTo-True-target] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[From-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[common_name-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[displayName-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[UserDisplayName-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[initiatedBy.user.displayName-True-actor] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[TargetUserDisplayName-True-target] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[appDisplayName-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[resourceDisplayName-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[deviceDisplayName-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[displayMessage-False-None] PASSED
tests/test_identity.py::test_identity_fields_by_name_across_products[targetResources.displayName-False-None] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[jason-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[JASON-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[jason@corp.example-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[CORP\\jason-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[CORP+jason-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[jason.cheng-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[Jason Cheng-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[Cheng Jason-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[jason(uid=1000)-True] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[jason2-False] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[jason2@corp.example-False] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[amy@jason.example-False] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[CORP+monitor-False] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[bounce+fc75.d6-jason-False] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[j.jason-False] PASSED
tests/test_identity.py::test_one_name_in_many_shapes[WIN10$-False] PASSED
tests/test_identity.py::test_values_that_are_not_people PASSED
tests/test_identity.py::test_links_come_from_the_sites_own_pipeline_lookups PASSED
tests/test_identity.py::test_a_name_resolves_to_all_its_names_in_the_home_domain PASSED
tests/test_identity.py::test_a_query_is_widened_never_narrowed_and_not_also_widens_the_exclusion PASSED
tests/test_identity.py::test_names_in_a_question PASSED
tests/test_identity.py::test_build_reads_only_identity_fields_and_the_sites_lookups PASSED
tests/test_identity.py::test_the_tool_layer_widens_the_query_it_sends PASSED
tests/test_identity.py::test_the_question_note_names_the_people_and_skips_ai_only_logins PASSED
tests/test_identity.py::test_the_page_routes 2026-12-30T03:21:23.782241Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:23.783836Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_identity.py::test_live_lookup_finds_a_name_the_directory_does_not_know PASSED
tests/test_identity.py::test_an_ai_chat_only_login_gets_names_only_from_its_own_lookups PASSED
tests/test_identity.py::test_people_suggestions_and_rejections PASSED
tests/test_identity.py::test_account_incidents_name_the_person PASSED
tests/test_identity.py::test_a_name_prefix_leaves_out_the_other_people_it_matches PASSED
tests/test_identity.py::test_the_tool_layer_reads_what_the_prefix_matches_then_excludes PASSED
tests/test_identity.py::test_excluded_names_are_kept_with_the_step PASSED
tests/test_identity.py::test_a_system_tag_after_a_second_at_is_not_another_domain PASSED
tests/test_identity.py::test_a_name_is_added_once_to_an_or_list_of_the_persons_fields PASSED
tests/test_import_batch_flow.py::test_web_ui_flow_control_batch_and_rate_are_preserved 2026-12-30T03:21:29.855428Z [info     ] No archives to import
PASSED
tests/test_import_batch_flow.py::test_no_flow_control_captures_config_defaults 2026-12-30T03:21:29.919380Z [info     ] No archives to import
PASSED
tests/test_import_batch_flow.py::test_seeding_is_guarded_in_source PASSED
tests/test_import_jvm_throttle.py::test_ring_buffer_is_the_early_signal PASSED
tests/test_import_jvm_throttle.py::test_buffer_pause_beats_low_journal PASSED
tests/test_import_jvm_throttle.py::test_heap_alone_triggers_slow_then_pause PASSED
tests/test_import_jvm_throttle.py::test_journal_alone_still_works PASSED
tests/test_import_jvm_throttle.py::test_most_severe_signal_wins PASSED
tests/test_import_jvm_throttle.py::test_unknown_heap_is_ignored PASSED
tests/test_import_jvm_throttle.py::test_monitoring_disabled_is_normal PASSED
tests/test_import_jvm_throttle.py::test_failed_check_before_ever_working_does_not_deadlock 2026-12-30T03:21:29.952613Z [warning  ] Journal endpoint unreachable; import proceeds at user rate without journal throttling error=404
PASSED
tests/test_import_jvm_throttle.py::test_failed_check_after_working_is_failsafe_pause 2026-12-30T03:21:29.955502Z [warning  ] Journal check failed mid-import (target unreachable/stuck) — pausing until it recovers error=timeout
PASSED
tests/test_import_jvm_throttle.py::test_elevated_backlog_not_draining_escalates_to_pause PASSED
tests/test_import_jvm_throttle.py::test_elevated_backlog_that_is_draining_stays_slow PASSED
tests/test_import_lock.py::test_claim_success PASSED
tests/test_import_lock.py::test_claim_conflict PASSED
tests/test_import_lock.py::test_release PASSED
tests/test_import_lock.py::test_release_wrong_owner PASSED
tests/test_import_lock.py::test_same_job_reclaim PASSED
tests/test_incident_event_span.py::test_the_silent_source_link_covers_the_messages_and_where_they_stop PASSED
tests/test_incident_event_span.py::test_other_detections_keep_their_span PASSED
tests/test_incident_event_span.py::test_the_ai_evidence_of_a_silent_source_is_what_it_sent_before PASSED
tests/test_incident_event_span.py::test_silent_baseline_is_the_window_the_detection_read PASSED
tests/test_incident_retention_hint.py::test_oldest_kept_ignores_event_sets_and_uncalculated_ranges 2026-12-30T03:21:29.997298Z [warning  ] Graylog index ranges not read  error=x server=s1
PASSED
tests/test_incident_retention_hint.py::test_the_incident_list_marks_what_graylog_no_longer_holds 2026-12-30T03:21:30.498917Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:30.499728Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:30.553138Z [warning  ] Graylog index ranges not read  error=down server=s1
PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_internal_sets_are_protected[gl-events] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_internal_sets_are_protected[gl-system-events] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_internal_sets_are_protected[gl_system_events] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_internal_sets_are_protected[gl-events-2] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_internal_sets_are_protected[gl-system-events-archive] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_user_sets_are_clearable[graylog] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_user_sets_are_clearable[jt_restored] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_user_sets_are_clearable[filesrv] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_user_sets_are_clearable[custom_idx] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_empty_prefix_is_protected[] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_empty_prefix_is_protected[   ] PASSED
tests/test_index_cleaner.py::TestProtectedIndexSets::test_empty_prefix_is_protected[None] PASSED
tests/test_index_cleaner.py::TestIndicesListParsing::test_reads_dict_wrapped_indices PASSED
tests/test_index_cleaner.py::TestIndicesListParsing::test_sizes_come_from_all_shards PASSED
tests/test_index_cleaner.py::TestIndicesListParsing::test_closed_indices_are_counted PASSED
tests/test_index_cleaner.py::TestIndicesListParsing::test_an_index_listed_twice_is_counted_once PASSED
tests/test_index_cleaner.py::TestIndicesListParsing::test_bare_list_shape_still_works PASSED
tests/test_index_cleaner.py::TestIndicesListParsing::test_empty_and_malformed_payloads_yield_nothing PASSED
tests/test_index_cleaner.py::TestIndicesListParsing::test_missing_size_is_zero_not_an_error PASSED
tests/test_index_cleaner.py::test_rotates_before_deleting_and_keeps_the_new_write_index 2026-12-30T03:21:33.646987Z [warning  ] Cleared index set before import deleted=2 failed=0 index_set=graylog kept_write_index=graylog_9
PASSED
tests/test_index_cleaner.py::test_refuses_to_clear_a_graylog_internal_index_set PASSED
tests/test_index_cleaner.py::test_unknown_write_index_aborts_without_deleting PASSED
tests/test_index_cleaner.py::test_list_index_sets_reports_count_and_size PASSED
tests/test_index_cleaner.py::test_list_index_sets_hides_internal_sets PASSED
tests/test_index_set_coverage.py::test_empty_or_none_means_all PASSED
tests/test_index_set_coverage.py::test_star_means_all_even_over_config PASSED
tests/test_index_set_coverage.py::test_single_string_backward_compatible PASSED
tests/test_index_set_coverage.py::test_list_value PASSED
tests/test_index_set_coverage.py::test_empty_falls_back_to_global_config PASSED
tests/test_index_set_coverage.py::test_explicit_value_overrides_global_config PASSED
tests/test_index_set_coverage.py::test_none_covers_all_index_sets PASSED
tests/test_index_set_coverage.py::test_restricting_reports_skipped_index_sets 2026-12-30T03:21:36.836173Z [warning  ] Index sets NOT covered by this OpenSearch export — their logs will NOT be archived and will be lost when Graylog retention deletes them covered=['graylog'] skipped=['PVE Hosts', 'Wazuh']
PASSED
tests/test_index_set_coverage.py::test_explicit_prefix_skips_api_lookup PASSED
tests/test_index_set_coverage.py::test_index_sets_without_prefix_are_ignored PASSED
tests/test_index_set_coverage.py::test_graylog_internal_event_sets_are_not_a_coverage_gap 2026-12-30T03:21:36.963676Z [info     ] Graylog-internal event index sets not selected (no ingested logs) internal=['Graylog Events', 'Graylog System Events']
PASSED
tests/test_index_set_coverage.py::test_a_real_log_set_left_out_still_warns_beside_internal_ones 2026-12-30T03:21:37.014111Z [info     ] Graylog-internal event index sets not selected (no ingested logs) internal=['Graylog Events', 'Graylog System Events']
2026-12-30T03:21:37.014612Z [warning  ] Index sets NOT covered by this OpenSearch export — their logs will NOT be archived and will be lost when Graylog retention deletes them covered=['graylog'] skipped=['PVE Hosts', 'Wazuh']
PASSED
tests/test_index_set_coverage.py::test_internal_prefix_rule_matches_the_clear_guard PASSED
tests/test_index_set_coverage.py::test_job_note_and_result_for_internal_only_omission PASSED
tests/test_index_set_coverage.py::test_coverage_chip_is_green_when_only_internal_sets_are_left_out PASSED
tests/test_index_set_coverage.py::test_job_result_json_round_trips PASSED
tests/test_indexer_failure_autofix.py::test_parse_failure_message_extracts_field_and_reason PASSED
tests/test_indexer_failure_autofix.py::test_parse_failure_rejects_log_prefix_tokens PASSED
tests/test_indexer_failure_autofix.py::test_get_indexer_failure_details_aggregates_fields PASSED
tests/test_indexer_failure_autofix.py::test_remediate_pins_fields_and_cycles_never_deletes 2026-12-30T03:21:37.266243Z [info     ] Custom mappings applied        failed=0 ok=2 total=2
2026-12-30T03:21:37.268469Z [info     ] Auto-remediated indexer-failure fields as string fields=['Keywords', 'foo'] index_set=idx1
PASSED
tests/test_indexer_failure_autofix.py::test_iterator_metadata_fallback_degrades_not_crashes PASSED
tests/test_indexer_failure_autofix.py::test_long_overflow_numeric_tracked_as_string PASSED
tests/test_inline_remediation.py::test_mid_import_remediate_pins_new_fields_on_rise 2026-12-30T03:21:37.304076Z [warning  ] Mid-import auto-remediation applied failures_delta=5 fields=['Keywords']
PASSED
tests/test_inline_remediation.py::test_mid_import_remediate_noop_when_no_rise PASSED
tests/test_inline_remediation.py::test_mid_import_remediate_skips_already_pinned_field PASSED
tests/test_inline_remediation.py::test_bulk_inline_remediation_resends_failed_docs 2026-12-30T03:21:37.353013Z [info     ] Bulk import starting           archives=1 batch_docs=10000 indices_to_create=1 target_pattern=jt_restored total_messages=2
2026-12-30T03:21:37.353791Z [info     ] Bulk re-sent failed docs after remediation fields=['Keywords'] reindexed=1 resent=1 still_failed=0
2026-12-30T03:21:37.354004Z [warning  ] Could not verify documents at the destination error="'_C' object has no attribute 'post'"
2026-12-30T03:21:37.354182Z [info     ] Bulk import completed          archives=1 at_destination=-1 duration=0.0s failed=0 indexed=2 sent=2
PASSED
tests/test_inline_remediation.py::test_check_capacity_uses_measured_override PASSED
tests/test_inline_remediation.py::test_capacity_abort_is_overridable PASSED
tests/test_inline_remediation.py::test_import_job_persists_retry_config 2026-12-30T03:21:37.450704Z [info     ] No archives to import
PASSED
tests/test_integration.py::test_cross_conflict_actual_os_mapping PASSED
tests/test_integration.py::test_field_schema_zlib_in_preflight PASSED
tests/test_integration.py::test_timezone_dedup_correctness PASSED
tests/test_integration.py::test_timezone_retention_correctness PASSED
tests/test_integration.py::test_archive_write_read_integrity 2026-12-30T03:21:42.486089Z [info     ] Archive written                messages=50 path=/tmp/tmp_vpmxs0g/test/stream1/2026/01/01/test_stream1_20260101T000000Z_20260101T010000Z_001.json.gz size_mb=0.00
PASSED
tests/test_integration.py::test_coverage_ratio_timezone PASSED
tests/test_integrity.py::test_key_gen_and_load_roundtrip PASSED
tests/test_integrity.py::test_env_key_overrides_file PASSED
tests/test_integrity.py::test_hmac_depends_on_key PASSED
tests/test_integrity.py::test_seal_noop_when_disabled PASSED
tests/test_integrity.py::test_seal_writes_hmac_and_ledger PASSED
tests/test_integrity.py::test_verify_ok_when_untouched PASSED
tests/test_integrity.py::test_tamper_detected_even_if_db_checksum_rewritten PASSED
tests/test_integrity.py::test_verify_skip_when_not_sealed PASSED
tests/test_integrity.py::test_verifier_flags_tampered 2026-12-30T03:21:44.458494Z [info     ] Verification started           total_archives=1
2026-12-30T03:21:44.459644Z [error    ] TAMPERED archive (HMAC mismatch) archive_id=1 path=/dev/shm/jtp/full/test_verifier_flags_tampered0/a.json.gz
2026-12-30T03:21:44.460627Z [info     ] Verification completed         corrupted=0 missing=0 orphans=0 tampered=1 total=1 valid=0
PASSED
tests/test_integrity.py::test_notify_tampered_line_is_distinct PASSED
tests/test_ipam.py::test_off_by_default PASSED
tests/test_ipam.py::test_probe_reads_the_server_and_spots_a_key_that_can_change_data PASSED
tests/test_ipam.py::test_a_refused_key_and_a_tool_outside_the_list PASSED
tests/test_ipam.py::test_subnets_count_as_internal_and_a_failed_sync_keeps_the_last_list 2026-12-30T03:21:44.564698Z [warning  ] jt-ipam subnets not refreshed; the previous list stays error='jt-ipam answered HTTP 500'
2026-12-30T03:21:44.574344Z [warning  ] jt-ipam subnets not refreshed; the previous list stays error='jt-ipam returned 1 subnets where 20 were kept; the previous list stays'
PASSED
tests/test_ipam.py::test_incident_addresses_get_their_record_or_are_marked_unregistered PASSED
tests/test_ipam.py::test_jt_ipam_data_stays_inside_unless_allowed PASSED
tests/test_ipam.py::test_chat_tools_follow_the_switches PASSED
tests/test_ipam.py::test_the_notification_names_the_host PASSED
tests/test_ipam.py::test_settings_mask_the_key_and_never_send_it_to_a_new_url 2026-12-30T03:21:45.644091Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:45.645087Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:45.708825Z [info     ] Audit                          action=ipam_settings_saved detail='enabled=True url=https://ipam.test/api/mcp internal=True enrich=True assets=False chat=True external_llm=False' ip=testclient user=localadmin
2026-12-30T03:21:45.748114Z [info     ] Audit                          action=ipam_settings_saved detail='enabled=True url=https://ipam.test/api/mcp internal=True enrich=True assets=False chat=True external_llm=False' ip=testclient user=localadmin
PASSED
tests/test_ipam.py::test_the_recommended_set_is_the_default_and_nothing_is_listed_twice PASSED
tests/test_ipam.py::test_internal_domains_and_subnet_filters PASSED
tests/test_ipam.py::test_enrichment_says_whether_a_host_is_reachable_from_the_internet PASSED
tests/test_job_cancel_stale_view.py::test_cancelling_an_ended_job_is_refused_and_changes_nothing 2026-12-30T03:21:46.479739Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:46.480739Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_job_cancel_stale_view.py::test_cancelling_a_running_job_still_works 2026-12-30T03:21:47.122592Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:47.123554Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:47.162382Z [info     ] Audit                          action=job_cancelled detail='job=live-1' ip=testclient user=localadmin
PASSED
tests/test_job_cancel_stale_view.py::test_unknown_job_is_404_and_leaves_no_flag 2026-12-30T03:21:47.679171Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:47.680154Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_job_cancel_stale_view.py::test_job_lists_refresh_and_cancel_confirms_against_live_state PASSED
tests/test_job_eta.py::test_the_real_site_reports_about_53_days PASSED
tests/test_job_eta.py::test_no_estimate_before_there_is_signal PASSED
tests/test_job_eta.py::test_finished_and_non_running_jobs_have_no_estimate PASSED
tests/test_job_eta.py::test_a_malformed_start_time_does_not_raise PASSED
tests/test_job_eta.py::test_naive_start_times_are_treated_as_utc PASSED
tests/test_job_notes.py::test_a_clean_import_still_gets_a_note PASSED
tests/test_job_notes.py::test_the_summary_keeps_whatever_note_already_existed PASSED
tests/test_job_notes.py::test_a_shortfall_at_the_destination_is_stated PASSED
tests/test_job_notes.py::test_no_shortfall_is_not_mentioned PASSED
tests/test_job_notes.py::test_both_exporters_lead_with_a_summary PASSED
tests/test_known_benign.py::test_a_condition_is_checked_before_it_is_stored PASSED
tests/test_known_benign.py::test_conditional_rules_wait_for_a_count_and_unconditional_ones_drop PASSED
tests/test_known_benign.py::test_what_a_condition_leaves_decides_the_finding PASSED
tests/test_known_benign.py::test_a_flood_of_findings_costs_a_bounded_number_of_counts PASSED
tests/test_known_benign.py::test_an_old_database_gets_the_condition_column_and_keeps_its_rows PASSED
tests/test_known_benign.py::test_own_addresses_are_checked_and_canonical PASSED
tests/test_known_benign.py::test_ten_thousand_own_addresses_are_kept_and_compared_quickly PASSED
tests/test_known_benign.py::test_adjacent_own_addresses_are_merged_without_adding_any PASSED
tests/test_known_benign.py::test_a_set_of_networks_answers_like_reading_all_of_them PASSED
tests/test_known_benign.py::test_own_addresses_are_not_external_in_incidents PASSED
tests/test_known_benign.py::test_the_chat_note_lists_own_addresses_and_rules_in_force PASSED
tests/test_known_benign.py::test_a_long_own_list_is_named_in_part_and_marked_in_each_result PASSED
tests/test_known_benign.py::test_the_chat_gets_the_note_but_an_ai_only_login_does_not PASSED
tests/test_known_benign.py::test_an_incident_analysis_sees_the_entries_that_apply PASSED
tests/test_known_benign.py::test_a_scheduled_answer_about_known_addresses_only_is_labelled PASSED
tests/test_known_benign.py::test_api_conditions 2026-12-30T03:21:56.329018Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:56.330030Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:56.411799Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=* detector=ids_alert_passed entity=* days=never condition=source_ip:45.33.32.250 AND source_port:51820 reason=WireGuard' ip=testclient user=localadmin
PASSED
tests/test_known_benign.py::test_settings_save_checks_own_addresses 2026-12-30T03:21:57.078430Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:57.079801Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:57.173065Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=2 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
PASSED
tests/test_known_benign.py::test_ten_thousand_own_addresses_survive_a_save_and_a_restart 2026-12-30T03:21:57.846264Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:21:57.847563Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:21:59.262013Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=10000 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
PASSED
tests/test_known_benign.py::test_the_config_file_reads_the_same_with_and_without_libyaml PASSED
tests/test_known_benign.py::test_runner_applies_conditions_and_counts_the_hit 2026-12-30T03:22:01.189070Z [info     ] Security analysis finished     findings=1 notified=1 queries=2 server=s1 source=scheduled status=ok suppressed=2
PASSED
tests/test_known_benign.py::test_ui_wiring PASSED
tests/test_local_admin.py::test_default_hash_is_empty PASSED
tests/test_local_admin.py::test_hash_generation PASSED
tests/test_local_admin.py::test_backward_compatible_config PASSED
tests/test_local_admin.py::test_localadmin_logs_in_even_when_graylog_configured 2026-12-30T03:22:01.909195Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:01.910238Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_local_admin.py::test_localadmin_wrong_password_rejected_without_graylog 2026-12-30T03:22:02.410727Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
PASSED
tests/test_local_admin.py::test_no_hash_means_no_local_login 2026-12-30T03:22:03.571704Z [warning  ] Audit                          action=login_failed detail='User: localadmin; no Graylog server answered' ip=testclient user=-
PASSED
tests/test_login_identity.py::test_a_restart_signs_out_a_graylog_login_only PASSED
tests/test_login_identity.py::test_login_signs_in_on_every_server_that_knows_the_account 2026-12-30T03:22:04.239047Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_login_signs_in_on_every_s0/config.yaml database=/dev/shm/jtp/full/test_login_signs_in_on_every_s0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:04.241129Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:04.242821Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:04.243358Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:04.244044Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:04.244778Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:04.245656Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:04.249022Z [info     ] Scheduler started
2026-12-30T03:22:04.250386Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:04.263768Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:04.264707Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a', 'gl-b', 'gl-c'] port=8991
2026-12-30T03:22:04.316323Z [info     ] This account is not signed in on another Graylog server error='Graylog rejected the username or password' server=c
2026-12-30T03:22:04.317609Z [info     ] Audit                          action=login_success detail='User: alice @ a' ip=testclient user=alice
2026-12-30T03:22:04.398527Z [info     ] API Audit listener stopped
2026-12-30T03:22:04.402662Z [info     ] Scheduler stopped
PASSED
tests/test_login_identity.py::test_after_a_restart_the_login_page_comes_back 2026-12-30T03:22:04.857390Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_after_a_restart_the_login0/config.yaml database=/dev/shm/jtp/full/test_after_a_restart_the_login0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:04.860122Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:04.860773Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:04.861215Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:04.861949Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:04.862986Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:04.863695Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:04.867977Z [info     ] Scheduler started
2026-12-30T03:22:04.868466Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:04.874362Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a', 'gl-b', 'gl-c'] port=8991
2026-12-30T03:22:04.879327Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:04.923477Z [info     ] Audit                          action=login_success detail='User: alice @ a' ip=testclient user=alice
2026-12-30T03:22:05.004510Z [info     ] Audit                          action=login_success detail='User: alice @ a' ip=testclient user=alice
2026-12-30T03:22:05.024289Z [info     ] API Audit listener stopped
2026-12-30T03:22:05.028852Z [info     ] Scheduler stopped
PASSED
tests/test_login_identity.py::test_ai_models_lists_from_the_form_without_leaking_the_key 2026-12-30T03:22:05.594129Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_ai_models_lists_from_the_0/config.yaml database=/dev/shm/jtp/full/test_ai_models_lists_from_the_0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:05.595571Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:05.596035Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:05.596386Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:05.597013Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:05.598115Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:05.599885Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:05.603127Z [info     ] Scheduler started
2026-12-30T03:22:05.603852Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:05.620639Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:05.621616Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a', 'gl-b', 'gl-c'] port=8991
2026-12-30T03:22:05.709724Z [info     ] Audit                          action=login_success detail='User: alice @ a' ip=testclient user=alice
2026-12-30T03:22:05.771501Z [info     ] API Audit listener stopped
2026-12-30T03:22:05.775730Z [info     ] Scheduler stopped
PASSED
tests/test_login_identity.py::test_the_model_is_picked_from_a_list PASSED
tests/test_login_restart_notice.py::test_the_reason_is_read_from_the_browsers_own_session PASSED
tests/test_login_restart_notice.py::test_the_login_page_shows_the_notice_in_every_language PASSED
tests/test_login_roles.py::test_reader_is_refused_and_gets_no_session 2026-12-30T03:22:07.145325Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_reader_is_refused_and_get0/config.yaml database=/dev/shm/jtp/full/test_reader_is_refused_and_get0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:07.147587Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:07.148580Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:07.149117Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:07.149894Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:07.150660Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:07.151253Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:07.159248Z [info     ] Scheduler started
2026-12-30T03:22:07.159897Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:07.164214Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a'] port=8991
2026-12-30T03:22:07.187773Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:07.216694Z [warning  ] Audit                          action=login_failed detail='User: reader1 @ a: no allowed role; roles=Reader' ip=testclient user=-
2026-12-30T03:22:07.217500Z [warning  ] Graylog login refused: no role allowed to use jt-glogarch allowed=['Admin'] reason='no allowed role' roles=['Reader'] server=a user=reader1
2026-12-30T03:22:07.245429Z [info     ] API Audit listener stopped
2026-12-30T03:22:07.250753Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_admin_role_signs_in 2026-12-30T03:22:07.841209Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_admin_role_signs_in0/config.yaml database=/dev/shm/jtp/full/test_admin_role_signs_in0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:07.842884Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:07.843708Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:07.844221Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:07.844974Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:07.845724Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:07.846646Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:07.850529Z [info     ] Scheduler started
2026-12-30T03:22:07.851007Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:07.858517Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a'] port=8991
2026-12-30T03:22:07.864218Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:07.904411Z [info     ] No Graylog session for this login (token login, or sessions unavailable) error='not in this test' server=a
2026-12-30T03:22:07.904866Z [info     ] Audit                          action=login_success detail='User: admin @ a' ip=testclient user=admin
2026-12-30T03:22:07.932016Z [info     ] API Audit listener stopped
2026-12-30T03:22:07.944917Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_star_permission_signs_in_without_the_admin_role 2026-12-30T03:22:08.600976Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_star_permission_signs_in_0/config.yaml database=/dev/shm/jtp/full/test_star_permission_signs_in_0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:08.602736Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:08.603362Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:08.603816Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:08.604475Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:08.605044Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:08.605806Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:08.609134Z [info     ] Scheduler started
2026-12-30T03:22:08.609588Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:08.613316Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a'] port=8991
2026-12-30T03:22:08.632539Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:08.657446Z [info     ] No Graylog session for this login (token login, or sessions unavailable) error='not in this test' server=a
2026-12-30T03:22:08.657970Z [info     ] Audit                          action=login_success detail='User: star @ a' ip=testclient user=star
2026-12-30T03:22:08.671885Z [info     ] API Audit listener stopped
2026-12-30T03:22:08.676009Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_a_role_added_in_config_signs_in 2026-12-30T03:22:09.241131Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_a_role_added_in_config_si0/config.yaml database=/dev/shm/jtp/full/test_a_role_added_in_config_si0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:09.243211Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:09.244365Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:09.245172Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:09.246013Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:09.247217Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:09.247932Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:09.253254Z [info     ] Scheduler started
2026-12-30T03:22:09.253823Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:09.258243Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:09.259393Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a'] port=8991
2026-12-30T03:22:09.294067Z [info     ] No Graylog session for this login (token login, or sessions unavailable) error='not in this test' server=a
2026-12-30T03:22:09.294585Z [info     ] Audit                          action=login_success detail='User: ops @ a' ip=testclient user=ops
2026-12-30T03:22:09.319507Z [info     ] API Audit listener stopped
2026-12-30T03:22:09.323043Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_star_in_config_restores_the_old_behaviour 2026-12-30T03:22:09.915079Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_star_in_config_restores_t0/config.yaml database=/dev/shm/jtp/full/test_star_in_config_restores_t0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:09.916810Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:09.917499Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:09.918114Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:09.918822Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:09.920064Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:09.920696Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:09.924972Z [info     ] Scheduler started
2026-12-30T03:22:09.925436Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:09.931212Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a'] port=8991
2026-12-30T03:22:09.933994Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:09.995264Z [info     ] No Graylog session for this login (token login, or sessions unavailable) error='not in this test' server=a
2026-12-30T03:22:09.995924Z [info     ] Audit                          action=login_success detail='User: reader1 @ a' ip=testclient user=reader1
2026-12-30T03:22:10.011438Z [info     ] API Audit listener stopped
2026-12-30T03:22:10.015634Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_token_login_is_checked_and_shows_the_owner 2026-12-30T03:22:11.328558Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_token_login_is_checked_an0/config.yaml database=/dev/shm/jtp/full/test_token_login_is_checked_an0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:11.330237Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:11.331367Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:11.332746Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:11.333590Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:11.334306Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:11.335018Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:11.340718Z [info     ] Scheduler started
2026-12-30T03:22:11.341248Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:11.347428Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:11.348352Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a'] port=8991
2026-12-30T03:22:11.404555Z [info     ] No Graylog session for this login (token login, or sessions unavailable) error='not in this test' server=a
2026-12-30T03:22:11.405445Z [info     ] Audit                          action=login_success detail='User: tokenowner @ a' ip=testclient user=tokenowner
2026-12-30T03:22:11.422546Z [info     ] API Audit listener stopped
2026-12-30T03:22:11.426978Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_roles_that_cannot_be_read_refuse_the_login 2026-12-30T03:22:11.925853Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_roles_that_cannot_be_read0/config.yaml database=/dev/shm/jtp/full/test_roles_that_cannot_be_read0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:11.927389Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:11.927958Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:11.928434Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:11.929137Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:11.929762Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:11.930491Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:11.933996Z [info     ] Scheduler started
2026-12-30T03:22:11.934631Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:11.953800Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:11.956878Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a'] port=8991
2026-12-30T03:22:12.111488Z [warning  ] Audit                          action=login_failed detail='User: admin @ a: user name not readable (sessions HTTP 500); roles=' ip=testclient user=-
2026-12-30T03:22:12.112859Z [warning  ] Graylog login refused: no role allowed to use jt-glogarch allowed=['Admin'] reason='user name not readable (sessions HTTP 500)' roles=[] server=a user=admin
2026-12-30T03:22:12.137507Z [info     ] API Audit listener stopped
2026-12-30T03:22:12.144668Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_admin_on_a_second_server_signs_in 2026-12-30T03:22:12.941577Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_admin_on_a_second_server_0/config.yaml database=/dev/shm/jtp/full/test_admin_on_a_second_server_0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:12.942984Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:12.943669Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:12.944141Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:12.944763Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:12.945277Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:12.945857Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:12.949051Z [info     ] Scheduler started
2026-12-30T03:22:12.949498Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:12.953748Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a', 'gl-b'] port=8991
2026-12-30T03:22:12.956598Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:13.013650Z [warning  ] Audit                          action=login_failed detail='User: reader1 @ a: no allowed role; roles=Reader' ip=testclient user=-
2026-12-30T03:22:13.014639Z [warning  ] Graylog login refused: no role allowed to use jt-glogarch allowed=['Admin'] reason='no allowed role' roles=['Reader'] server=a user=reader1
2026-12-30T03:22:13.018056Z [info     ] No Graylog session for this login (token login, or sessions unavailable) error='not in this test' server=b
2026-12-30T03:22:13.018987Z [info     ] This account is not signed in on another Graylog server error='not in this test' server=a
2026-12-30T03:22:13.019480Z [info     ] Audit                          action=login_success detail='User: reader1 @ b' ip=testclient user=reader1
2026-12-30T03:22:13.043710Z [info     ] API Audit listener stopped
2026-12-30T03:22:13.051327Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_localadmin_still_signs_in 2026-12-30T03:22:13.622932Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_localadmin_still_signs_in0/config.yaml database=/dev/shm/jtp/full/test_localadmin_still_signs_in0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:13.624595Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:13.625141Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:13.625572Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:13.626280Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:13.626929Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:13.627492Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:13.630434Z [info     ] Scheduler started
2026-12-30T03:22:13.630973Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:13.634857Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1', 'gl-a'] port=8991
2026-12-30T03:22:13.641190Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:13.811811Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:13.813180Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:13.904622Z [info     ] API Audit listener stopped
2026-12-30T03:22:13.908819Z [info     ] Scheduler stopped
PASSED
tests/test_login_roles.py::test_a_session_from_before_the_check_counts_as_signed_out PASSED
tests/test_login_roles.py::test_role_rule[roles0-perms0-allowed0-False] PASSED
tests/test_login_roles.py::test_role_rule[roles1-perms1-allowed1-True] PASSED
tests/test_login_roles.py::test_role_rule[roles2-perms2-allowed2-True] PASSED
tests/test_login_roles.py::test_role_rule[roles3-perms3-allowed3-True] PASSED
tests/test_login_roles.py::test_role_rule[roles4-perms4-allowed4-False] PASSED
tests/test_login_security.py::test_the_new_hash_is_salted_and_checks PASSED
tests/test_login_security.py::test_the_hash_of_an_earlier_version_still_checks PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[] PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[   ] PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[x] 2026-12-30T03:22:14.865162Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
2026-12-30T03:22:14.866231Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[scrypt$1$2] 2026-12-30T03:22:14.872711Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
2026-12-30T03:22:14.872971Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[scrypt$16384$8$1$!!$!!] 2026-12-30T03:22:14.876446Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=Error
2026-12-30T03:22:14.876729Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=Error
PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[scrypt$a$8$1$AAAA$AAAA] 2026-12-30T03:22:14.880714Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
2026-12-30T03:22:14.880999Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[scrypt$16385$8$1$AAAA$AAAA] 2026-12-30T03:22:14.884943Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
2026-12-30T03:22:14.885259Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[bcrypt$16384$8$1$AAAA$AAAA] 2026-12-30T03:22:14.889095Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
2026-12-30T03:22:14.889390Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[scrypt$1073741824$8$1$AAAA$AAAA] 2026-12-30T03:22:14.893264Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
2026-12-30T03:22:14.893649Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
PASSED
tests/test_login_security.py::test_a_damaged_hash_refuses_and_does_not_raise[scrypt$16384$8$1$AAAA$] 2026-12-30T03:22:14.898197Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
2026-12-30T03:22:14.898531Z [warning  ] web.localadmin_password_hash cannot be read; set a new password with 'glogarch hash-password' error=ValueError
PASSED
tests/test_login_security.py::test_an_old_hash_is_replaced_only_after_a_successful_sign_in 2026-12-30T03:22:15.466581Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
2026-12-30T03:22:15.646285Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:15.647367Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:15.750096Z [info     ] Audit                          action=logout detail= ip=testclient user=localadmin
2026-12-30T03:22:16.004217Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:17.454476Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_login_security.py::test_a_config_that_cannot_be_written_does_not_stop_the_sign_in PASSED
tests/test_login_security.py::test_a_password_changed_in_the_file_meanwhile_is_not_overwritten 2026-12-30T03:22:19.103615Z [warning  ] The localadmin password hash could not be stored in the new format; the old one stays in use error='the hash in config.yaml is not the one in use'
2026-12-30T03:22:19.106233Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_login_security.py::test_five_wrong_passwords_pause_the_name_and_the_pause_ends 2026-12-30T03:22:19.661627Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
2026-12-30T03:22:19.727033Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
2026-12-30T03:22:19.770866Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
2026-12-30T03:22:19.817816Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
2026-12-30T03:22:19.865758Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
2026-12-30T03:22:19.934367Z [warning  ] Audit                          action=login_limited detail='User: localadmin; too many failed sign-ins, paused for 60 s' ip=testclient user=-
2026-12-30T03:22:20.871715Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:20.872700Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_login_security.py::test_the_pause_never_grows_past_five_minutes PASSED
tests/test_login_security.py::test_other_addresses_and_names_are_not_affected PASSED
tests/test_login_security.py::test_many_names_from_one_address_are_limited_too PASSED
tests/test_login_security.py::test_a_success_clears_the_name_and_an_outage_does_not_count PASSED
tests/test_login_security.py::test_the_table_stays_small_and_keeps_the_address_counter PASSED
tests/test_login_security.py::test_graylog_down_does_not_pause_anyone 2026-12-30T03:22:21.627946Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:21.805667Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:22.018916Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:22.184760Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:22.346121Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:22.502692Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:22.679121Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:22.798050Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:22.947204Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:23.125372Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:23.262206Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
2026-12-30T03:22:23.493527Z [warning  ] Audit                          action=login_failed detail='User: (not recorded: no known account); no Graylog server answered' ip=testclient user=-
PASSED
tests/test_login_security.py::test_the_wait_parameter_is_a_small_number_only PASSED
tests/test_login_security.py::test_an_unknown_name_is_not_recorded PASSED
tests/test_login_security.py::test_a_known_name_is_recorded 2026-12-30T03:22:27.397149Z [info     ] Audit                          action=login_success detail='User: alice @ gl' ip=192.0.2.7 user=alice
2026-12-30T03:22:27.514257Z [warning  ] Audit                          action=login_failed detail='User: Alice' ip=testclient user=-
2026-12-30T03:22:27.600652Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
PASSED
tests/test_login_security.py::test_sign_ins_and_changes_reach_the_system_log PASSED
tests/test_login_security.py::test_a_deleted_archive_names_the_user_in_the_log PASSED
tests/test_login_security.py::test_one_event_is_one_line_without_colour_codes PASSED
tests/test_login_security.py::test_a_traceback_keeps_its_lines_and_hides_local_variables PASSED
tests/test_login_security.py::test_colours_only_at_a_terminal PASSED
tests/test_login_security.py::test_a_refused_mcp_token_is_logged_without_the_token PASSED
tests/test_login_security.py::test_the_version_is_logged_at_start PASSED
tests/test_login_security.py::test_a_downloaded_report_is_recorded 2026-12-30T03:22:31.677735Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:31.678615Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:31.725236Z [info     ] Audit                          action=report_downloaded detail='report=daily file=r.pdf' ip=testclient user=localadmin
PASSED
tests/test_login_security.py::test_only_new_gaps_are_logged PASSED
tests/test_markdown_bold.py::test_no_bold_marker_is_left_as_literal_asterisks PASSED
tests/test_memguard.py::test_mem_action_tiers PASSED
tests/test_memguard.py::test_fail_open_when_unreadable PASSED
tests/test_memguard.py::test_reads_real_meminfo_on_linux PASSED
tests/test_misp.py::test_off_by_default PASSED
tests/test_misp.py::test_only_a_read_only_key_is_accepted PASSED
tests/test_misp.py::test_what_went_wrong_is_said[403-refused the API key] PASSED
tests/test_misp.py::test_what_went_wrong_is_said[401-refused the API key] PASSED
tests/test_misp.py::test_what_went_wrong_is_said[502-HTTP 502] PASSED
tests/test_misp.py::test_another_web_server_is_not_misp PASSED
tests/test_misp.py::test_fingerprint_spellings PASSED
tests/test_misp.py::test_one_certificate_is_accepted_by_its_fingerprint PASSED
tests/test_misp.py::test_what_an_attribute_holds[ip-src-45.33.32.5-got0] PASSED
tests/test_misp.py::test_what_an_attribute_holds[ip-dst|port-45.33.32.5|443-got1] PASSED
tests/test_misp.py::test_what_an_attribute_holds[ip-dst-10.0.0.1-got2] PASSED
tests/test_misp.py::test_what_an_attribute_holds[ip-dst-0.0.0.0/0-got3] PASSED
tests/test_misp.py::test_what_an_attribute_holds[ip-dst-45.33.32.5/32-got4] PASSED
tests/test_misp.py::test_what_an_attribute_holds[ip-src-2620:7:6001::101-got5] PASSED
tests/test_misp.py::test_what_an_attribute_holds[domain|ip-a.evil.example|45.33.32.5-got6] PASSED
tests/test_misp.py::test_what_an_attribute_holds[hostname-WWW.Evil.example-got7] PASSED
tests/test_misp.py::test_what_an_attribute_holds[domain-com.tw-got8] PASSED
tests/test_misp.py::test_what_an_attribute_holds[domain-localhost-got9] PASSED
tests/test_misp.py::test_what_an_attribute_holds[hostname|port-c2.evil.example|8080-got10] PASSED
tests/test_misp.py::test_what_an_attribute_holds[filename|sha256-a|b.exe|abababababababababababababababababababababababababababababababab-got11] PASSED
tests/test_misp.py::test_what_an_attribute_holds[md5-zz-got12] PASSED
tests/test_misp.py::test_what_an_attribute_holds[sha1-ABABABABABABABABABABABABABABABABABABABAB-got13] PASSED
tests/test_misp.py::test_what_an_attribute_holds[domain-None-got14] PASSED
tests/test_misp.py::test_a_sync_keeps_what_can_be_used_and_why_it_is_listed PASSED
tests/test_misp.py::test_every_page_is_read_also_when_misp_gives_fewer_than_asked PASSED
tests/test_misp.py::test_a_far_smaller_list_is_not_kept_unless_the_settings_changed 2026-12-30T03:22:40.296216Z [warning  ] MISP sync failed               error='MISP returned 3 indicators where 1000 were kept; the previous list stays'
PASSED
tests/test_misp.py::test_a_failure_keeps_the_list 2026-12-30T03:22:40.373094Z [warning  ] MISP sync failed               error='MISP refused the API key (check the key, its allowed addresses and its expiry date)'
PASSED
tests/test_misp.py::test_settings_changed_during_a_sync 2026-12-30T03:22:40.432863Z [warning  ] MISP sync failed               error='The MISP settings were changed during the sync; this download was not kept'
PASSED
tests/test_misp.py::test_a_started_sync_always_ends PASSED
tests/test_misp.py::test_event_titles_stay_inside_with_an_external_llm PASSED
tests/test_misp.py::test_a_listed_domain_in_the_archives_is_found PASSED
tests/test_misp.py::test_settings 2026-12-30T03:22:41.554815Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:41.555714Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:41.665834Z [info     ] Audit                          action=misp_settings_saved detail='enabled=True url=https://misp.test days=90 to_ids=True published=True every=24h' ip=testclient user=localadmin
2026-12-30T03:22:41.740065Z [info     ] Audit                          action=misp_settings_saved detail='enabled=True url=https://misp.test days=90 to_ids=True published=True every=24h' ip=testclient user=localadmin
2026-12-30T03:22:41.843489Z [info     ] Audit                          action=misp_settings_saved detail='enabled=True url=https://other.test days=90 to_ids=True published=True every=24h' ip=testclient user=localadmin
PASSED
tests/test_misp.py::test_schedule 2026-12-30T03:22:42.018272Z [info     ] MISP indicators read           result={'count': 5, 'rows': 7, 'events': 2, 'seconds': 0.0}
2026-12-30T03:22:42.020882Z [warning  ] MISP sync failed               error='MISP answered HTTP 500'
PASSED
tests/test_multi_admin_guards.py::test_editing_a_schedule_keeps_it_disabled_and_keeps_its_server 2026-12-30T03:22:42.576000Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:42.576920Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:42.616112Z [info     ] Audit                          action=schedule_saved detail='name=exp-b cron=0 3 * * *' ip=testclient user=localadmin
2026-12-30T03:22:42.634003Z [info     ] Audit                          action=schedule_saved detail='name=exp-b cron=0 3 * * *' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_schedule_with_unknown_server_is_refused 2026-12-30T03:22:43.373959Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:43.375417Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_clearing_keep_indices_on_edit_actually_clears_it 2026-12-30T03:22:44.079284Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:44.080284Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:44.122939Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=os type=export
2026-12-30T03:22:44.123347Z [info     ] Audit                          action=schedule_saved detail='name=os cron=0 3 * * *' ip=testclient user=localadmin
2026-12-30T03:22:44.143620Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=os type=export
2026-12-30T03:22:44.144136Z [info     ] Audit                          action=schedule_saved detail='name=os cron=0 3 * * *' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_run_now_export_is_refused_while_an_export_of_that_server_runs 2026-12-30T03:22:44.905657Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:44.906567Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:44.951997Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=exp type=export
2026-12-30T03:22:44.952516Z [info     ] Audit                          action=schedule_saved detail='name=exp cron=0 3 * * *' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_run_now_cleanup_runs_in_background_with_the_schedules_retention 2026-12-30T03:22:45.954642Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_run_now_cleanup_runs_in_b0/config.yaml database=/dev/shm/jtp/full/test_run_now_cleanup_runs_in_b0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:22:45.956283Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:22:45.957071Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:22:45.957672Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:22:45.958459Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:22:45.959019Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:22:45.959949Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:22:45.965182Z [info     ] Scheduler started
2026-12-30T03:22:45.966079Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:22:45.966560Z [info     ] API Audit disabled
2026-12-30T03:22:45.970266Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:22:46.099893Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:46.100894Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:46.130010Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=cln type=cleanup
2026-12-30T03:22:46.130690Z [info     ] Audit                          action=schedule_saved detail='name=cln cron=0 4 * * *' ip=testclient user=localadmin
2026-12-30T03:22:46.146122Z [info     ] Audit                          action=schedule_run_now detail='cln cleanup started' ip=testclient user=localadmin
2026-12-30T03:22:46.163472Z [info     ] Scheduled cleanup completed    bytes_freed=0 files_deleted=0 retention_days=1500 retention_source=schedule
2026-12-30T03:22:46.176363Z [info     ] API Audit listener stopped
2026-12-30T03:22:46.181136Z [info     ] Scheduler stopped
PASSED
tests/test_multi_admin_guards.py::test_audit_toggle_with_a_stale_desired_state_changes_nothing 2026-12-30T03:22:46.790651Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:46.791378Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_deleting_a_server_still_used_by_a_schedule_is_refused 2026-12-30T03:22:47.413600Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:47.414651Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:47.461408Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=exp-b type=export
2026-12-30T03:22:47.461809Z [info     ] Audit                          action=schedule_saved detail='name=exp-b cron=0 3 * * *' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_deleting_an_archive_that_is_being_imported_is_refused 2026-12-30T03:22:48.146828Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:48.147909Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_clearing_an_index_set_while_an_import_writes_there_is_refused 2026-12-30T03:22:48.852418Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:48.853585Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_cancelling_an_ended_in_memory_only_job_is_refused 2026-12-30T03:22:49.924431Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:49.925323Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_multi_admin_guards.py::test_scheduled_exports_publish_live_progress PASSED
tests/test_multi_server.py::test_config_supports_multiple_servers PASSED
tests/test_multi_server.py::test_get_server_by_name PASSED
tests/test_multi_server.py::test_get_opensearch_per_server_block PASSED
tests/test_multi_server.py::test_get_opensearch_empty_block_falls_back PASSED
tests/test_multi_server.py::test_get_opensearch_backward_compatible PASSED
tests/test_multi_server.py::test_scheduler_reads_server_from_config PASSED
tests/test_multi_server.py::test_schedule_ui_has_server_selector PASSED
tests/test_multi_server.py::test_schedule_js_saves_server PASSED
tests/test_multi_server.py::test_schedule_js_loads_server_on_edit PASSED
tests/test_no_outside_connection.py::test_every_client_is_stopped PASSED
tests/test_no_outside_connection.py::test_this_machine_is_still_reachable PASSED
tests/test_notify_cancelled.py::test_cancelled_import_notifies_as_cancelled PASSED
tests/test_notify_cancelled.py::test_real_errors_before_a_cancel_are_still_shown PASSED
tests/test_notify_cancelled.py::test_uncancelled_errors_still_report_as_errors PASSED
tests/test_notify_format.py::test_export_ok_has_emoji PASSED
tests/test_notify_format.py::test_export_err_has_warning_emoji PASSED
tests/test_notify_format.py::test_verify_fail_has_x_emoji PASSED
tests/test_notify_format.py::test_error_title_has_x_emoji PASSED
tests/test_notify_format.py::test_export_body_per_line PASSED
tests/test_notify_format.py::test_url_shortening_in_errors PASSED
tests/test_notify_format.py::test_all_langs_have_same_keys PASSED
tests/test_notify_format.py::test_overflow_only_run_is_not_titled_as_error PASSED
tests/test_notify_format.py::test_real_error_still_outranks_overflow PASSED
tests/test_notify_format.py::test_clean_run_stays_success PASSED
tests/test_notify_format.py::test_notification_values_line_up_in_one_column[export_body-en] PASSED
tests/test_notify_format.py::test_notification_values_line_up_in_one_column[export_body-zh-TW] PASSED
tests/test_notify_format.py::test_notification_values_line_up_in_one_column[import_body-en] PASSED
tests/test_notify_format.py::test_notification_values_line_up_in_one_column[import_body-zh-TW] PASSED
tests/test_notify_format.py::test_notification_values_line_up_in_one_column[cleanup_body-en] PASSED
tests/test_notify_format.py::test_notification_values_line_up_in_one_column[cleanup_body-zh-TW] PASSED
tests/test_notify_format.py::test_notification_values_line_up_in_one_column[verify_body-en] PASSED
tests/test_notify_format.py::test_notification_values_line_up_in_one_column[verify_body-zh-TW] PASSED
tests/test_notify_format.py::test_zh_bodies_use_fullwidth_colons[en] PASSED
tests/test_notify_format.py::test_zh_bodies_use_fullwidth_colons[zh-TW] PASSED
tests/test_notify_format.py::test_overflow_timestamps_show_local_time_not_only_utc PASSED
tests/test_notify_format.py::test_overflow_timestamp_formatting_never_raises_on_junk PASSED
tests/test_notify_format.py::test_telegram_body_escapes_html_and_is_monospace PASSED
tests/test_notify_format.py::test_overflow_notice_states_how_many_were_not_read PASSED
tests/test_notify_ja.py::test_ja_has_exactly_the_english_keys PASSED
tests/test_notify_ja.py::test_ja_placeholders_match_english PASSED
tests/test_notify_ja.py::test_ja_has_no_traditional_chinese_characters PASSED
tests/test_notify_ja.py::test_ja_uses_fullwidth_punctuation_next_to_japanese PASSED
tests/test_notify_ja.py::test_ja_keeps_the_status_emoji PASSED
tests/test_notify_ja.py::test_ja_values_line_up_in_one_column[export_body] PASSED
tests/test_notify_ja.py::test_ja_values_line_up_in_one_column[import_body] PASSED
tests/test_notify_ja.py::test_ja_values_line_up_in_one_column[cleanup_body] PASSED
tests/test_notify_ja.py::test_ja_values_line_up_in_one_column[verify_body] PASSED
tests/test_notify_ja.py::test_lookup_returns_japanese_when_language_is_ja PASSED
tests/test_notify_ja.py::test_real_import_notification_is_japanese PASSED
tests/test_notify_ja.py::test_test_notification_endpoint_has_a_japanese_branch PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[-] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://192.0.2.10:8990/-https://192.0.2.10:8990] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[http://jt.example-http://jt.example] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[ftp://x-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://u:p@h-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h/x-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h?a=1-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[javascript:alert(1)-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h x-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h#-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h?-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h:abc-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h:99999-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h"x-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h<x-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://h|x-None] PASSED
tests/test_notify_links.py::test_the_address_is_a_bare_origin[https://[2001:db8::1]:8990-https://[2001:db8::1]:8990] PASSED
tests/test_notify_links.py::test_each_incident_links_to_itself_when_an_address_is_set PASSED
tests/test_notify_links.py::test_no_address_no_links PASSED
tests/test_notify_links.py::test_email_turns_only_our_own_links_into_links PASSED
tests/test_notify_links.py::test_link_reads_the_saved_address PASSED
tests/test_notify_links.py::test_settings_store_the_language_and_the_address 2026-12-30T03:22:51.010452Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:51.011534Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:51.049489Z [info     ] Audit                          action=notify_config_saved detail='Notification settings updated' ip=testclient user=localadmin
PASSED
tests/test_notify_links.py::test_the_runner_passes_the_incident_id_and_the_page_opens_it PASSED
tests/test_notify_links.py::test_a_link_opened_while_signed_out_comes_back_after_login 2026-12-30T03:22:51.775247Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:51.776300Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:52.285686Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[/security?incident=7-/security?incident=7] PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[//evil.example/x-/] PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[https://evil.example-/] PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[/\\evil.example-/] PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[/logout-/] PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[/x\ny-/] PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[-/] PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[None-/] PASSED
tests/test_notify_links.py::test_after_login_only_goes_to_a_page_of_this_site[/a"onfocus=x-/a"onfocus=x] PASSED
tests/test_notify_links.py::test_the_next_field_is_escaped_in_the_form PASSED
tests/test_notify_links.py::test_a_new_login_starts_without_the_previous_users_graylog_identities 2026-12-30T03:22:54.086237Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:54.087012Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:54.226331Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_notify_rich.py::test_telegram_rich_escapes_and_formats PASSED
tests/test_notify_rich.py::test_non_rich_messages_keep_the_aligned_block PASSED
tests/test_notify_rich.py::test_security_notifications_are_rich_and_unindented PASSED
tests/test_notify_rich.py::test_incident_says_who_reported_it_where_and_what_the_waf_did PASSED
tests/test_notify_rich.py::test_rich_renderers_bold_only_our_headings_and_labels PASSED
tests/test_notify_rich.py::test_email_rich_body_is_paragraphs PASSED
tests/test_notify_rich.py::test_an_email_puts_label_rows_in_one_table_and_links_in_words PASSED
tests/test_notify_rich.py::test_utc_times_written_with_a_space_are_localized_too PASSED
tests/test_notify_test_endpoint.py::test_send_discord_params PASSED
tests/test_notify_test_endpoint.py::test_send_slack_params PASSED
tests/test_notify_test_endpoint.py::test_send_teams_params PASSED
tests/test_notify_test_endpoint.py::test_send_telegram_params PASSED
tests/test_notify_test_endpoint.py::test_send_nextcloud_talk_params PASSED
tests/test_notify_test_endpoint.py::test_send_zulip_params PASSED
tests/test_notify_test_endpoint.py::test_send_email_params PASSED
tests/test_notify_test_endpoint.py::test_test_endpoint_calls_match_signatures PASSED
tests/test_notify_webhook.py::test_webhook_posts_json_and_signs_it PASSED
tests/test_notify_webhook.py::test_webhook_without_secret_sends_no_signature_and_can_skip_tls_check PASSED
tests/test_notify_webhook.py::test_webhook_error_says_what_the_receiver_said PASSED
tests/test_notify_webhook.py::test_webhook_without_url_fails_without_sending PASSED
tests/test_notify_webhook.py::test_webhook_is_in_the_one_channel_list 2026-12-30T03:22:54.450970Z [info     ] Notification sent              channel=webhook notify_event=error
PASSED
tests/test_notify_webhook.py::test_settings_api_masks_url_and_secret_and_keeps_them_when_saved_masked 2026-12-30T03:22:55.206009Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:55.206694Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:55.314280Z [info     ] Audit                          action=notify_config_saved detail='Notification settings updated' ip=testclient user=localadmin
PASSED
tests/test_notify_webhook.py::test_settings_api_refuses_a_link_local_webhook_url 2026-12-30T03:22:56.180928Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:56.181880Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_notify_webhook.py::test_the_form_has_the_webhook_fields PASSED
tests/test_notify_webhook.py::test_webhook_against_a_real_http_receiver_that_checks_the_signature PASSED
tests/test_notify_zulip.py::test_zulip_posts_a_stream_message_with_basic_auth PASSED
tests/test_notify_zulip.py::test_zulip_uses_the_configured_topic PASSED
tests/test_notify_zulip.py::test_zulip_error_says_what_zulip_said PASSED
tests/test_notify_zulip.py::test_zulip_with_missing_settings_fails_without_sending PASSED
tests/test_notify_zulip.py::test_zulip_text_cannot_format_mention_or_link PASSED
tests/test_notify_zulip.py::test_zulip_long_line_and_full_width_labels PASSED
tests/test_notify_zulip.py::test_zulip_rich_keeps_code_spans_and_escapes_the_rest PASSED
tests/test_notify_zulip.py::test_zulip_gets_rich_from_the_channel_list PASSED
tests/test_notify_zulip.py::test_every_path_goes_through_one_channel_list 2026-12-30T03:22:57.261831Z [info     ] Notification sent              channel=zulip notify_event=error
PASSED
tests/test_notify_zulip.py::test_settings_api_masks_the_key_and_keeps_it_when_saved_masked 2026-12-30T03:22:58.127705Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:58.128664Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:22:58.218265Z [info     ] Audit                          action=notify_config_saved detail='Notification settings updated' ip=testclient user=localadmin
PASSED
tests/test_notify_zulip.py::test_settings_api_refuses_a_link_local_zulip_url 2026-12-30T03:22:58.910597Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:22:58.911597Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_opensearch_client.py::test_search_sort_uses_doc_not_id PASSED
tests/test_opensearch_multicluster.py::test_status_reports_per_server_vs_global 2026-12-30T03:23:00.148292Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:23:00.149378Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_opensearch_multicluster.py::test_reorder_is_server_aware 2026-12-30T03:23:00.740446Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:23:00.741839Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:23:00.812250Z [info     ] Audit                          action=opensearch_hosts_reordered detail='server=gl-a from=1 to=0' ip=testclient user=localadmin
PASSED
tests/test_opensearch_multicluster.py::test_reorder_without_server_touches_global 2026-12-30T03:23:01.324239Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:23:01.325030Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:23:01.354042Z [info     ] Audit                          action=opensearch_hosts_reordered detail='server=global from=1 to=0' ip=testclient user=localadmin
PASSED
tests/test_ops_capture.py::test_the_kernel_filter_lets_only_input_ports_through[ports0] PASSED
tests/test_ops_capture.py::test_the_kernel_filter_lets_only_input_ports_through[ports1] PASSED
tests/test_ops_capture.py::test_the_kernel_filter_lets_only_input_ports_through[ports2] PASSED
tests/test_ops_capture.py::test_packets_are_read PASSED
tests/test_ops_capture.py::test_a_large_datagram_is_put_together_from_its_fragments PASSED
tests/test_ops_capture.py::test_messages_of_every_form PASSED
tests/test_ops_capture.py::test_a_tcp_stream_is_cut_into_messages PASSED
tests/test_ops_capture.py::test_the_value_is_found_as_a_word_and_the_field_name_wins PASSED
tests/test_ops_capture.py::test_a_value_is_found_however_it_was_written[a"b-{"v":"a\"b"}] PASSED
tests/test_ops_capture.py::test_a_value_is_found_however_it_was_written[/x/y-{"v":"\/x\/y"}] PASSED
tests/test_ops_capture.py::test_a_value_is_found_however_it_was_written[\u4e2d\u6587\u503c-v=\xe4\xb8\xad\xe6\x96\x87\xe5\x80\xbc ] PASSED
tests/test_ops_capture.py::test_a_value_is_found_however_it_was_written[\u4e2d\u6587\u503c-{"v":"\u4e2d\u6587\u503c"}] PASSED
tests/test_ops_capture.py::test_a_value_is_found_however_it_was_written[long value st...-v=long value started here] PASSED
tests/test_ops_capture.py::test_the_memory_is_bounded_and_knows_how_far_back_it_reaches PASSED
tests/test_ops_capture.py::test_the_agent_stays_within_its_memory[packets-64] PASSED
tests/test_ops_capture.py::test_the_agent_stays_within_its_memory[fragments-30] PASSED
tests/test_ops_capture.py::test_the_agent_stays_within_its_memory[question-64] PASSED
tests/test_ops_capture.py::test_unfinished_fragments_are_forgotten PASSED
tests/test_ops_capture.py::test_a_stream_without_line_ends_is_looked_at_in_pieces PASSED
tests/test_ops_capture.py::test_the_best_matches_are_kept_when_the_value_is_everywhere PASSED
tests/test_ops_capture.py::test_the_agent_answers_and_keeps_its_ports_when_the_server_restarted PASSED
tests/test_ops_capture.py::test_the_agent_runs_on_old_python PASSED
tests/test_ops_capture.py::test_an_install_code_works_once_and_an_agent_is_known_by_its_token PASSED
tests/test_ops_capture.py::test_which_inputs_are_watched PASSED
tests/test_ops_capture.py::test_only_an_open_question_is_stored 2026-12-30T03:23:28.755477Z [warning  ] An answer of a capture agent could not be read host=gl1 server=s1
2026-12-30T03:23:28.755761Z [warning  ] An answer of a capture agent could not be read host=gl1 server=s1
2026-12-30T03:23:28.755967Z [warning  ] An answer of a capture agent could not be read host=gl1 server=s1
2026-12-30T03:23:28.756117Z [warning  ] An answer of a capture agent could not be read host=gl1 server=s1
PASSED
tests/test_ops_capture.py::test_a_flood_stops_at_the_daily_limit 2026-12-30T03:23:28.827234Z [warning  ] Refused messages not stored: the daily limit is reached limit=3 server=s1
2026-12-30T03:23:28.827800Z [warning  ] Refused messages not stored: the daily limit is reached limit=3 server=s1
PASSED
tests/test_ops_capture.py::test_a_turn PASSED
tests/test_ops_capture.py::test_what_was_not_found_is_listed PASSED
tests/test_ops_capture.py::test_a_sender_is_notified_once_and_the_text_stays_here PASSED
tests/test_ops_capture.py::test_a_copy_holds_only_our_own_fields PASSED
tests/test_ops_capture.py::test_a_message_is_sent_once_and_again_only_when_it_did_not_arrive PASSED
tests/test_ops_capture.py::test_sending_by_itself_is_audited_and_a_failing_audit_stops_nothing 2026-12-30T03:23:29.362893Z [info     ] Refused messages sent again    count=1 server=s1
2026-12-30T03:23:29.363296Z [info     ] Audit                          action=ops_messages_sent_again detail='server=s1 count=1 trigger=auto' ip=- user=-
2026-12-30T03:23:29.365535Z [info     ] Refused messages sent again    count=1 server=s1
2026-12-30T03:23:29.365877Z [warning  ] Audit record could not be written - this operation is NOT in the audit log action=ops_messages_sent_again error='disk full'
PASSED
tests/test_ops_capture.py::test_only_messages_naming_the_field_are_sent_by_themselves PASSED
tests/test_ops_capture.py::test_arrived_means_this_very_copy_is_searchable PASSED
tests/test_ops_capture.py::test_where_copies_may_go[gl1.example.org-12201-True] PASSED
tests/test_ops_capture.py::test_where_copies_may_go[192.0.2.1-12202-True] PASSED
tests/test_ops_capture.py::test_where_copies_may_go[::1-12201-True] PASSED
tests/test_ops_capture.py::test_where_copies_may_go[a b-12201-False] PASSED
tests/test_ops_capture.py::test_where_copies_may_go[-1-False] PASSED
tests/test_ops_capture.py::test_where_copies_may_go[gl1-9200-False] PASSED
tests/test_ops_capture.py::test_where_copies_may_go[gl1-0-False] PASSED
tests/test_ops_capture.py::test_the_pinned_key_is_what_openssl_says PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[http://h] PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[https://h/x] PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[https://h;id] PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[https://$(id)] PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[https://u@h] PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[https://h:99999] PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[https://h?x] PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[] PASSED
tests/test_ops_capture.py::test_an_address_is_only_an_address[https://h'] PASSED
tests/test_ops_capture.py::test_the_install_script_is_valid_shell_and_carries_the_agent PASSED
tests/test_ops_capture.py::test_an_agent_from_command_to_message 2026-12-30T03:23:30.860247Z [warning  ] A capture agent sent something unreadable error='not an object' host=gl1
PASSED
tests/test_ops_capture.py::test_setting_up_needs_a_graylog_sign_in PASSED
tests/test_ops_capture.py::test_the_agents_calls_need_no_page_login_and_nothing_else_is_open PASSED
tests/test_ops_capture.py::test_every_text_of_the_card_exists PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[opensearch busy] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[opensearch disk busy] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[opensearch not readable] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[batches take long, no other output] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[output threads] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[one processing thread] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[no cpu left] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[waiting for a lookup] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[processing paused] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[journal disk] PASSED
tests/test_ops_perf.py::test_the_slow_stage_is_the_one_named[messages lost] PASSED
tests/test_ops_perf.py::test_a_healthy_node_has_no_finding_and_every_stage_is_ok PASSED
tests/test_ops_perf.py::test_a_stream_output_is_only_blamed_when_there_is_one PASSED
tests/test_ops_perf.py::test_a_growing_journal_says_when_it_is_full_and_one_that_shrinks_when_it_is_empty PASSED
tests/test_ops_perf.py::test_one_bad_sample_is_not_a_finding PASSED
tests/test_ops_perf.py::test_a_node_that_cannot_be_read_gets_no_invented_figures PASSED
tests/test_ops_perf.py::test_no_sample_and_a_node_that_does_not_answer PASSED
tests/test_ops_perf.py::test_every_finding_reads_well_in_every_language PASSED
tests/test_ops_perf.py::test_messages_are_only_called_lost_by_the_finding_about_lost_messages PASSED
tests/test_ops_perf.py::test_lost_and_growing_are_told_once_and_ended_ones_are_kept PASSED
tests/test_ops_perf.py::test_the_trend_starts_at_the_first_sample_and_keeps_gaps PASSED
tests/test_ops_perf.py::test_a_changed_interval_does_not_break_the_line PASSED
tests/test_ops_perf.py::test_counters_become_rates_and_a_restart_gives_none PASSED
tests/test_ops_perf.py::test_samples_are_stored_thinned_and_pruned PASSED
tests/test_ops_perf.py::test_the_page_gets_the_flow_the_findings_and_the_trend[en] PASSED
tests/test_ops_perf.py::test_the_page_gets_the_flow_the_findings_and_the_trend[zh-TW] PASSED
tests/test_ops_perf.py::test_the_page_gets_the_flow_the_findings_and_the_trend[ja] PASSED
tests/test_ops_perf.py::test_the_settings_keep_the_sampling_choices PASSED
tests/test_ops_perf.py::test_a_check_that_fails_says_why_and_two_do_not_run_at_once 2026-12-30T03:23:35.605087Z [warning  ] Performance sample failed      error='All connection attempts failed' server=log4
PASSED
tests/test_ops_perf.py::test_the_model_explains_the_figures_in_a_conversation PASSED
tests/test_ops_perf.py::test_the_pdf_has_the_flow_and_the_findings PASSED
tests/test_ops_perf.py::test_the_notification_names_the_bottleneck[en-Process] PASSED
tests/test_ops_perf.py::test_the_notification_names_the_bottleneck[zh-TW-\u57f7\u884c\u7dd2] PASSED
tests/test_ops_perf.py::test_the_notification_names_the_bottleneck[ja-\u30b9\u30ec\u30c3\u30c9] PASSED
tests/test_ops_perf.py::test_the_schedule_takes_samples_unless_it_is_switched_off PASSED
tests/test_os_export_multiprefix.py::test_denominator_is_grand_total_across_prefixes 2026-12-30T03:23:35.897401Z [info     ] Index sets resolved for export covered=2 prefixes=['graylog', 'noise_38'] skipped=[]
2026-12-30T03:23:35.897793Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:23:35.898049Z [info     ] Found indices                  count=3 prefix=graylog
2026-12-30T03:23:35.898258Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:23:35.899182Z [info     ] Index time range               docs=20 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 00:59:59' index=graylog_0
2026-12-30T03:23:35.900327Z [info     ] Index time range               docs=10 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 00:59:59' index=graylog_1
2026-12-30T03:23:35.900913Z [info     ] Active write index             active=noise_38_write prefix=noise_38
2026-12-30T03:23:35.901152Z [info     ] Found indices                  count=2 prefix=noise_38
2026-12-30T03:23:35.901334Z [info     ] Skipping active write index    index=noise_38_write
2026-12-30T03:23:35.901903Z [info     ] Index time range               docs=5 idx_from='2026-07-02 00:00:00' idx_to='2026-07-02 00:59:59' index=noise_38_0
2026-12-30T03:23:35.902611Z [info     ] Export plan built              grand_total_docs=35 indices=3 prefixes=2
2026-12-30T03:23:35.902981Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:23:35.905902Z [info     ] Archive written (streaming)    messages=20 original_mb=0.00 path=/dev/shm/jtp/full/test_denominator_is_grand_tota0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:35.906805Z [info     ] Chunk exported                 index=graylog_0 messages=20 time_from='2026-07-01 00:00:00'
2026-12-30T03:23:35.907289Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_1
2026-12-30T03:23:35.910073Z [info     ] Archive written (streaming)    messages=10 original_mb=0.00 path=/dev/shm/jtp/full/test_denominator_is_grand_tota0/arch/s1/graylog_1/2026/07/01/s1_graylog_1_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:35.910892Z [info     ] Chunk exported                 index=graylog_1 messages=10 time_from='2026-07-01 00:00:00'
2026-12-30T03:23:35.911294Z [info     ] Single-scan export starting    batch_size=10000 index=noise_38_0
2026-12-30T03:23:35.913808Z [info     ] Archive written (streaming)    messages=5 original_mb=0.00 path=/dev/shm/jtp/full/test_denominator_is_grand_tota0/arch/s1/noise_38_0/2026/07/02/s1_noise_38_0_20260702T000000Z_20260702T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:35.914591Z [info     ] Chunk exported                 index=noise_38_0 messages=5 time_from='2026-07-02 00:00:00'
2026-12-30T03:23:35.915304Z [info     ] OpenSearch export completed    exported=3 job_id=job-mp-1 messages=35 skipped=0
PASSED
tests/test_os_export_multiprefix.py::test_progress_never_exceeds_total 2026-12-30T03:23:35.988186Z [info     ] Index sets resolved for export covered=2 prefixes=['graylog', 'noise_38'] skipped=[]
2026-12-30T03:23:35.988566Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:23:35.988818Z [info     ] Found indices                  count=3 prefix=graylog
2026-12-30T03:23:35.988989Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:23:35.989609Z [info     ] Index time range               docs=20 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 00:59:59' index=graylog_0
2026-12-30T03:23:35.990788Z [info     ] Index time range               docs=10 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 00:59:59' index=graylog_1
2026-12-30T03:23:35.991278Z [info     ] Active write index             active=noise_38_write prefix=noise_38
2026-12-30T03:23:35.991528Z [info     ] Found indices                  count=2 prefix=noise_38
2026-12-30T03:23:35.991687Z [info     ] Skipping active write index    index=noise_38_write
2026-12-30T03:23:35.992117Z [info     ] Index time range               docs=5 idx_from='2026-07-02 00:00:00' idx_to='2026-07-02 00:59:59' index=noise_38_0
2026-12-30T03:23:35.993318Z [info     ] Export plan built              grand_total_docs=35 indices=3 prefixes=2
2026-12-30T03:23:35.993824Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:23:35.997171Z [info     ] Archive written (streaming)    messages=20 original_mb=0.00 path=/dev/shm/jtp/full/test_progress_never_exceeds_to0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:35.998117Z [info     ] Chunk exported                 index=graylog_0 messages=20 time_from='2026-07-01 00:00:00'
2026-12-30T03:23:35.998691Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_1
2026-12-30T03:23:36.002298Z [info     ] Archive written (streaming)    messages=10 original_mb=0.00 path=/dev/shm/jtp/full/test_progress_never_exceeds_to0/arch/s1/graylog_1/2026/07/01/s1_graylog_1_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:36.003221Z [info     ] Chunk exported                 index=graylog_1 messages=10 time_from='2026-07-01 00:00:00'
2026-12-30T03:23:36.004567Z [info     ] Single-scan export starting    batch_size=10000 index=noise_38_0
2026-12-30T03:23:36.009148Z [info     ] Archive written (streaming)    messages=5 original_mb=0.00 path=/dev/shm/jtp/full/test_progress_never_exceeds_to0/arch/s1/noise_38_0/2026/07/02/s1_noise_38_0_20260702T000000Z_20260702T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:36.009962Z [info     ] Chunk exported                 index=noise_38_0 messages=5 time_from='2026-07-02 00:00:00'
2026-12-30T03:23:36.010827Z [info     ] OpenSearch export completed    exported=3 job_id=job-mp-1 messages=35 skipped=0
PASSED
tests/test_os_export_multiprefix.py::test_denominator_is_stable_no_regression 2026-12-30T03:23:36.081060Z [info     ] Index sets resolved for export covered=2 prefixes=['graylog', 'noise_38'] skipped=[]
2026-12-30T03:23:36.081321Z [info     ] Active write index             active=graylog_write prefix=graylog
2026-12-30T03:23:36.081492Z [info     ] Found indices                  count=3 prefix=graylog
2026-12-30T03:23:36.081625Z [info     ] Skipping active write index    index=graylog_write
2026-12-30T03:23:36.082086Z [info     ] Index time range               docs=20 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 00:59:59' index=graylog_0
2026-12-30T03:23:36.083032Z [info     ] Index time range               docs=10 idx_from='2026-07-01 00:00:00' idx_to='2026-07-01 00:59:59' index=graylog_1
2026-12-30T03:23:36.083540Z [info     ] Active write index             active=noise_38_write prefix=noise_38
2026-12-30T03:23:36.083772Z [info     ] Found indices                  count=2 prefix=noise_38
2026-12-30T03:23:36.083915Z [info     ] Skipping active write index    index=noise_38_write
2026-12-30T03:23:36.084220Z [info     ] Index time range               docs=5 idx_from='2026-07-02 00:00:00' idx_to='2026-07-02 00:59:59' index=noise_38_0
2026-12-30T03:23:36.084670Z [info     ] Export plan built              grand_total_docs=35 indices=3 prefixes=2
2026-12-30T03:23:36.084928Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_0
2026-12-30T03:23:36.087700Z [info     ] Archive written (streaming)    messages=20 original_mb=0.00 path=/dev/shm/jtp/full/test_denominator_is_stable_no_0/arch/s1/graylog_0/2026/07/01/s1_graylog_0_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:36.088605Z [info     ] Chunk exported                 index=graylog_0 messages=20 time_from='2026-07-01 00:00:00'
2026-12-30T03:23:36.088963Z [info     ] Single-scan export starting    batch_size=10000 index=graylog_1
2026-12-30T03:23:36.091328Z [info     ] Archive written (streaming)    messages=10 original_mb=0.00 path=/dev/shm/jtp/full/test_denominator_is_stable_no_0/arch/s1/graylog_1/2026/07/01/s1_graylog_1_20260701T000000Z_20260701T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:36.092009Z [info     ] Chunk exported                 index=graylog_1 messages=10 time_from='2026-07-01 00:00:00'
2026-12-30T03:23:36.092322Z [info     ] Single-scan export starting    batch_size=10000 index=noise_38_0
2026-12-30T03:23:36.094219Z [info     ] Archive written (streaming)    messages=5 original_mb=0.00 path=/dev/shm/jtp/full/test_denominator_is_stable_no_0/arch/s1/noise_38_0/2026/07/02/s1_noise_38_0_20260702T000000Z_20260702T010000Z_001.json.gz size_mb=0.00
2026-12-30T03:23:36.094837Z [info     ] Chunk exported                 index=noise_38_0 messages=5 time_from='2026-07-02 00:00:00'
2026-12-30T03:23:36.095529Z [info     ] OpenSearch export completed    exported=3 job_id=job-mp-1 messages=35 skipped=0
PASSED
tests/test_os_export_progress.py::test_denominator_is_accumulated_not_reset_per_prefix PASSED
tests/test_os_export_progress.py::test_update_job_uses_grand_total_not_prefix_total PASSED
tests/test_os_export_progress.py::test_denominator_is_stable_two_phase PASSED
tests/test_os_export_progress.py::test_grand_total_initialised_before_prefix_loop PASSED
tests/test_os_page_sizing.py::test_wide_docs_shrink_the_page 2026-12-30T03:23:36.117716Z [info     ] Fetching from index            index=idx shards=1 total=25000
2026-12-30T03:23:38.300945Z [info     ] Reducing OpenSearch page size for wide documents avg_doc_bytes=9130 index=idx page_size=1837 was=10000
2026-12-30T03:23:40.219812Z [info     ] Index fetch completed          fetched=25000 index=idx shards=1
PASSED
tests/test_os_page_sizing.py::test_typical_docs_keep_full_page 2026-12-30T03:23:40.229077Z [info     ] Fetching from index            index=idx shards=1 total=25000
2026-12-30T03:23:41.414378Z [info     ] Index fetch completed          fetched=25000 index=idx shards=1
PASSED
tests/test_os_page_sizing.py::test_adaptation_never_below_floor 2026-12-30T03:23:41.431122Z [info     ] Fetching from index            index=idx shards=1 total=3000
2026-12-30T03:23:47.655716Z [info     ] Reducing OpenSearch page size for wide documents avg_doc_bytes=120130 index=idx page_size=500 was=10000
2026-12-30T03:23:47.670701Z [info     ] Index fetch completed          fetched=3000 index=idx shards=1
PASSED
tests/test_os_page_sizing.py::test_adaptation_does_not_raise 2026-12-30T03:23:47.719053Z [info     ] Fetching from index            index=idx shards=1 total=12000
2026-12-30T03:23:49.037127Z [info     ] Reducing OpenSearch page size for wide documents avg_doc_bytes=9130 index=idx page_size=1837 was=10000
2026-12-30T03:23:49.352978Z [info     ] Index fetch completed          fetched=12000 index=idx shards=1
PASSED
tests/test_os_scan_reconcile.py::test_short_scan_raises_instead_of_reporting_success 2026-12-30T03:23:49.360132Z [info     ] Fetching from index            index=idx shards=1 total=8
2026-12-30T03:23:49.360608Z [error    ] Index scan returned fewer documents than the index reported. The chunks already written are valid, but this index is NOT completely archived for this run. expected=8 fetched=5 index=idx missing=3 per_shard=None shards=1
PASSED
tests/test_os_scan_reconcile.py::test_the_error_names_the_shard_count_when_it_can 2026-12-30T03:23:49.367310Z [info     ] Fetching from index            index=idx shards=4 total=8
2026-12-30T03:23:49.368545Z [error    ] Index scan returned fewer documents than the index reported. The chunks already written are valid, but this index is NOT completely archived for this run. expected=8 fetched=5 index=idx missing=3 per_shard={0: 5} shards=4
PASSED
tests/test_os_scan_reconcile.py::test_a_complete_scan_does_not_raise 2026-12-30T03:23:49.375759Z [info     ] Fetching from index            index=idx shards=1 total=16
2026-12-30T03:23:49.376284Z [info     ] Index fetch completed          fetched=16 index=idx shards=1
PASSED
tests/test_os_scan_reconcile.py::test_reading_more_than_counted_is_not_an_error 2026-12-30T03:23:49.384172Z [info     ] Fetching from index            index=idx shards=1 total=11
2026-12-30T03:23:49.384669Z [info     ] Index held more documents than the pre-scan count counted=11 fetched=14 index=idx
2026-12-30T03:23:49.384821Z [info     ] Index fetch completed          fetched=14 index=idx shards=1
PASSED
tests/test_os_scan_reconcile.py::test_an_intentional_early_stop_is_never_reported_as_loss 2026-12-30T03:23:49.391315Z [info     ] Fetching from index            index=idx shards=1 total=30
PASSED
tests/test_os_scan_reconcile.py::test_an_empty_index_is_not_a_short_scan PASSED
tests/test_os_shard_scan.py::test_the_old_single_cursor_really_did_drop_records 2026-12-30T03:23:49.400909Z [info     ] Fetching from index            index=idx shards=1 total=24
2026-12-30T03:23:49.401365Z [error    ] Index scan returned fewer documents than the index reported. The chunks already written are valid, but this index is NOT completely archived for this run. expected=24 fetched=22 index=idx missing=2 per_shard=None shards=1
PASSED
tests/test_os_shard_scan.py::test_per_shard_scan_returns_every_document 2026-12-30T03:23:49.408121Z [info     ] Fetching from index            index=idx shards=4 total=24
2026-12-30T03:23:49.410677Z [info     ] Index fetch completed          fetched=24 index=idx shards=4
PASSED
tests/test_os_shard_scan.py::test_merged_output_is_in_global_timestamp_order 2026-12-30T03:23:49.417048Z [info     ] Fetching from index            index=idx shards=4 total=24
2026-12-30T03:23:49.419225Z [info     ] Index fetch completed          fetched=24 index=idx shards=4
PASSED
tests/test_os_shard_scan.py::test_every_shard_request_pins_the_primary_copy 2026-12-30T03:23:49.424648Z [info     ] Fetching from index            index=idx shards=4 total=24
2026-12-30T03:23:49.426768Z [info     ] Index fetch completed          fetched=24 index=idx shards=4
PASSED
tests/test_os_shard_scan.py::test_bytes_in_flight_stay_within_the_single_page_budget 2026-12-30T03:23:49.434286Z [info     ] Fetching from index            index=idx shards=4 total=1600
2026-12-30T03:23:49.451022Z [info     ] Reducing OpenSearch page size for wide documents avg_doc_bytes=9068 index=idx page_size=231 was=2500
2026-12-30T03:23:49.453303Z [info     ] Reducing OpenSearch page size for wide documents avg_doc_bytes=9068 index=idx page_size=231 was=2500
2026-12-30T03:23:49.455811Z [info     ] Reducing OpenSearch page size for wide documents avg_doc_bytes=9068 index=idx page_size=231 was=2500
2026-12-30T03:23:49.458256Z [info     ] Reducing OpenSearch page size for wide documents avg_doc_bytes=9068 index=idx page_size=231 was=2500
2026-12-30T03:23:49.484108Z [info     ] Index fetch completed          fetched=1600 index=idx shards=4
PASSED
tests/test_os_shard_scan.py::test_no_prefetch_outlives_a_cancelled_scan 2026-12-30T03:23:49.493189Z [info     ] Fetching from index            index=idx shards=4 total=800
PASSED
tests/test_os_shard_scan.py::test_a_single_shard_index_is_scanned_exactly_as_before 2026-12-30T03:23:49.557159Z [info     ] Fetching from index            index=idx shards=1 total=9
2026-12-30T03:23:49.557755Z [info     ] Index fetch completed          fetched=9 index=idx shards=1
PASSED
tests/test_os_shard_scan.py::test_an_intentional_early_stop_is_never_reported_as_loss 2026-12-30T03:23:49.565251Z [info     ] Fetching from index            index=idx shards=4 total=24
PASSED
tests/test_os_upgrade_paths.py::test_upgrade_says_when_python_changed PASSED
tests/test_os_upgrade_paths.py::test_backup_does_not_need_the_installed_package PASSED
tests/test_os_upgrade_paths.py::test_version_probe_does_not_read_the_source_tree PASSED
tests/test_os_upgrade_paths.py::test_setuptools_is_ensured_before_building PASSED
tests/test_os_upgrade_paths.py::test_offline_upgrade_refuses_a_bundle_for_another_python_before_changing_anything PASSED
tests/test_os_upgrade_paths.py::test_fallback_backup_snippet_really_backs_up PASSED
tests/test_os_upgrade_paths.py::test_scripts_are_valid_bash PASSED
tests/test_overflow_holes.py::test_migration_adds_the_column_and_round_trips PASSED
tests/test_overflow_holes.py::test_coverage_has_a_one_millisecond_hole_at_the_overflow PASSED
tests/test_overflow_holes.py::test_without_an_overflow_the_hour_is_fully_covered PASSED
tests/test_overflow_holes.py::test_the_hole_reaches_both_dedup_rules_from_one_place 2026-12-30T03:23:49.955329Z [warning  ] Could not read archived ids for an overflow hole — that millisecond will be refilled whole error="[Errno 2] No such file or directory: 'a.json.gz'" ms=2026-09-09T08:25:02.000Z path=a.json.gz
PASSED
tests/test_overflow_holes.py::test_an_os_archive_of_the_hour_closes_the_hole PASSED
tests/test_overflow_holes.py::test_multiple_and_out_of_range_overflows PASSED
tests/test_overflow_holes.py::test_truncation_record_carries_the_count 2026-12-30T03:23:50.095857Z [info     ] Total messages to fetch        total=14
2026-12-30T03:23:50.098689Z [info     ] Advancing time window for deep pagination carry=4 fetched_so_far=4 new_from='2026-09-09 08:25:02' old_from='2026-09-09 08:25:00'
2026-12-30T03:23:50.102783Z [warning  ] Single-millisecond overflow during API export: more than 4 messages share 2026-09-09T08:25:02.000Z; Graylog's REST API cannot page past it. Kept the first 4, skipping the rest of this millisecond and continuing. Re-run this window in OpenSearch Direct mode to capture them all.
PASSED
tests/test_overflow_holes.py::test_the_refill_excludes_ids_the_api_archive_already_holds 2026-12-30T03:23:50.158670Z [info     ] Overflow hole: excluding already-archived ids ids=3 ms=2026-09-09T08:25:02.000Z
PASSED
tests/test_overflow_holes.py::test_an_unreadable_archive_degrades_to_the_range_refill 2026-12-30T03:23:50.221946Z [warning  ] Could not read archived ids for an overflow hole — that millisecond will be refilled whole error="[Errno 2] No such file or directory: '/dev/shm/jtp/full/test_an_unreadable_archive_deg0/missing.json.gz'" ms=2026-09-09T08:25:02.000Z path=/dev/shm/jtp/full/test_an_unreadable_archive_deg0/missing.json.gz
PASSED
tests/test_pack_guide.py::test_every_language_has_the_same_keys_and_placeholders PASSED
tests/test_pack_guide.py::test_japanese_is_not_copied_chinese PASSED
tests/test_pack_guide.py::test_cjk_uses_fullwidth_punctuation[zh-TW] PASSED
tests/test_pack_guide.py::test_cjk_uses_fullwidth_punctuation[ja] PASSED
tests/test_pack_guide.py::test_chinese_uses_taiwan_terms PASSED
tests/test_pack_guide.py::test_sop_has_all_three_procedures_in_the_asked_language[en-heads0] PASSED
tests/test_pack_guide.py::test_sop_has_all_three_procedures_in_the_asked_language[zh-TW-heads1] PASSED
tests/test_pack_guide.py::test_sop_has_all_three_procedures_in_the_asked_language[ja-heads2] PASSED
tests/test_pack_guide.py::test_only_the_other_languages_are_absent PASSED
tests/test_pack_guide.py::test_unknown_language_falls_back_to_english PASSED
tests/test_pack_guide.py::test_a_paused_stream_is_named_as_a_step PASSED
tests/test_pack_guide.py::test_no_stream_means_no_start_step PASSED
tests/test_pack_guide.py::test_a_stream_rule_on_a_hostname_must_be_changed PASSED
tests/test_pack_guide.py::test_pipeline_connection_steps_follow_the_pack PASSED
tests/test_pack_guide.py::test_missing_lookup_table_is_listed PASSED
tests/test_pack_guide.py::test_alert_notification_facts PASSED
tests/test_pack_guide.py::test_required_version_comes_from_the_pack PASSED
tests/test_pack_guide.py::test_a_false_version_claim_is_not_repeated PASSED
tests/test_pack_guide.py::test_a_converted_file_names_only_its_own_version PASSED
tests/test_pack_guide.py::test_values_cannot_become_markup PASSED
tests/test_pack_guide.py::test_code_span_survives_backticks_in_the_value PASSED
tests/test_pack_guide.py::test_notes_replace_the_untranslated_description PASSED
tests/test_pack_guide.py::test_without_notes_the_description_is_labelled_as_original PASSED
tests/test_pack_guide.py::test_no_input_note_drops_the_create_input_step PASSED
tests/test_pack_guide.py::test_upgrade_and_uninstall_name_what_this_pack_leaves_behind PASSED
tests/test_pack_guide.py::test_rules_without_a_shared_prefix_are_listed PASSED
tests/test_pack_guide.py::test_a_long_list_is_named_by_its_prefix PASSED
tests/test_pack_guide.py::test_no_pipelines_means_no_extractor_step PASSED
tests/test_pack_guide.py::test_upgrade_notes_from_the_library_come_before_the_steps PASSED
tests/test_pack_guide.py::test_zip_holds_the_pack_and_the_guide[en-SOP-install-upgrade-uninstall.md] PASSED
tests/test_pack_guide.py::test_zip_holds_the_pack_and_the_guide[zh-TW-SOP-\u5b89\u88dd-\u5347\u7d1a-\u89e3\u9664\u5b89\u88dd.md] PASSED
tests/test_pack_guide.py::test_zip_holds_the_pack_and_the_guide[ja-SOP-\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb-\u30a2\u30c3\u30d7\u30b0\u30ec\u30fc\u30c9-\u30a2\u30f3\u30a4\u30f3\u30b9\u30c8\u30fc\u30eb.md] PASSED
tests/test_pack_guide.py::test_a_converted_download_says_so PASSED
tests/test_pack_guide.py::test_library_notes_are_found_and_bad_ones_are_harmless 2026-12-30T03:23:50.379395Z [warning  ] Unreadable guide notes in the library error='Expecting value: line 1 column 1 (char 0)' path=/dev/shm/jtp/full/test_library_notes_are_found_a0/guide-notes.i18n
PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[aruba-clearpass] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[aruba-cx] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[bind-dns] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[esxi] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[extrahop] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[hpe-comware] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[apache] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[aruba] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[check-point] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[cisco-switch] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[crowdstrike] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[data-retention] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[eagle-api] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[f5-bigip] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[fortiadc] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[fortigate] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[fortiwan] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[hyper-v] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[iis] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[imperva-waf] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[linux-login] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[ms-dns] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[nextcloud] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[nginx] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[nutanix] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[palo-alto] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[pcap] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[proxmox] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[qnap] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[sophos] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[sql-server] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[suricata] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[synology] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[trend-apex] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[unifi] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[vcenter] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[wazuh] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[windows-ad] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[windows-fileserver] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[windows-logon] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[linux-auditd] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[linux-syslog] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[mail_zimbra_pmg] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[netflow] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[pfsense_opnsense] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[samba] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[skyhigh-swg] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[ucs] PASSED
tests/test_pack_guide.py::test_every_real_pack_gets_a_complete_guide_in_every_language[windows-dhcp] PASSED
tests/test_pack_privacy_gate.py::test_the_gate_and_its_denylist_are_present PASSED
tests/test_pack_privacy_gate.py::test_every_published_pack_passes_the_privacy_gate PASSED
tests/test_pack_privacy_gate.py::test_the_gate_catches_what_it_is_there_for PASSED
tests/test_pack_privacy_gate.py::test_an_account_name_nobody_listed_is_caught_too PASSED
tests/test_pack_privacy_gate.py::test_every_published_owner_field_is_admin_or_empty PASSED
tests/test_pack_queries_field_scoped.py::test_the_check_reads_queries_right[(message:"authentication failure") AND NOT "dc2$"-words0] PASSED
tests/test_pack_queries_field_scoped.py::test_the_check_reads_queries_right[app:pve AND corosync AND message:"is up"-words1] PASSED
tests/test_pack_queries_field_scoped.py::test_the_check_reads_queries_right[SubjectUserName:*"$"-words2] PASSED
tests/test_pack_queries_field_scoped.py::test_the_check_reads_queries_right[EventID:5137 AND created-words3] PASSED
tests/test_pack_queries_field_scoped.py::test_the_check_reads_queries_right[source:dc1 AND user_name:/.*[$]/ AND NOT (a:x OR b:"y z") AND c:[1 TO 5] AND _exists_:d-words4] PASSED
tests/test_pack_queries_field_scoped.py::test_the_check_reads_queries_right[*-words5] PASSED
tests/test_pack_queries_field_scoped.py::test_every_published_pack_query_names_its_field PASSED
tests/test_packs.py::test_real_packs_are_understood[mail_zimbra_pmg-121-99-1-1-1-19] PASSED
tests/test_packs.py::test_real_packs_are_understood[pfsense_opnsense-59-54-3-0-2-0] PASSED
tests/test_packs.py::test_real_packs_are_understood[samba-56-42-1-1-1-11] PASSED
tests/test_packs.py::test_real_packs_are_understood[netflow-1-0-0-0-1-0] PASSED
tests/test_packs.py::test_notes_on_pfsense_are_reported_before_install PASSED
tests/test_packs.py::test_taken_rule_or_pipeline_title_blocks_because_graylog_rolls_back PASSED
tests/test_packs.py::test_a_stream_is_flagged_as_starting_paused PASSED
tests/test_packs.py::test_a_check_it_could_not_make_is_never_reported_as_clean PASSED
tests/test_packs.py::test_version_constraint PASSED
tests/test_packs.py::test_references_outside_the_pack PASSED
tests/test_packs.py::test_rule_renamed_only_in_title_is_flagged PASSED
tests/test_packs.py::test_validate_refuses[change0-UUID] PASSED
tests/test_packs.py::test_validate_refuses[change1-rev] PASSED
tests/test_packs.py::test_validate_refuses[change2-rev] PASSED
tests/test_packs.py::test_validate_refuses[change3-name] PASSED
tests/test_packs.py::test_validate_refuses[change4-entity list] PASSED
tests/test_packs.py::test_validate_refuses[change5-malformed] PASSED
tests/test_packs.py::test_validate_refuses_repeated_entity_ids PASSED
tests/test_packs.py::test_diff_names_what_changed PASSED
tests/test_packs.py::test_a_number_the_browser_rewrites_is_not_a_change PASSED
tests/test_packs.py::test_new_revision_keeps_the_id_whatever_the_edit_says PASSED
tests/test_packs.py::test_library_keeps_revisions_and_refuses_overwrite PASSED
tests/test_packs.py::test_library_files_are_not_world_readable PASSED
tests/test_packs.py::test_a_published_pack_can_be_edited_but_not_deleted PASSED
tests/test_packs.py::test_junk_in_the_library_is_ignored 2026-12-30T03:24:01.848073Z [warning  ] Unreadable file in the content pack library error='Expecting property name enclosed in double quotes: line 1 column 2 (char 1)' path=/dev/shm/jtp/full/test_junk_in_the_library_is_ig0/local/bad.json
2026-12-30T03:24:01.848851Z [warning  ] Not a valid content pack, ignored path=/dev/shm/jtp/full/test_junk_in_the_library_is_ig0/local/notpack.json
PASSED
tests/test_packs.py::test_the_published_library_holds_only_packs_the_owner_agreed_to_publish PASSED
tests/test_packs.py::test_the_local_library_is_outside_everything_that_gets_shipped PASSED
tests/test_packs.py::test_the_code_of_this_feature_gets_through_the_gate PASSED
tests/test_packs.py::test_the_wheel_would_carry_a_published_pack PASSED
tests/test_packs.py::test_graylog_calls_need_a_graylog_signin PASSED
tests/test_packs.py::test_the_library_works_without_any_graylog_signin PASSED
tests/test_packs.py::test_install_from_library_uploads_then_installs_and_lists_paused_streams PASSED
tests/test_packs.py::test_install_is_rechecked_on_the_server_not_trusted_from_the_page PASSED
tests/test_packs.py::test_failed_install_leaves_no_uploaded_revision_behind PASSED
tests/test_packs.py::test_failed_install_does_not_delete_a_revision_that_was_already_there PASSED
tests/test_packs.py::test_same_revision_with_other_content_is_not_silently_installed PASSED
tests/test_packs.py::test_editing_on_graylog_adds_a_revision_and_keeps_the_old_one PASSED
tests/test_packs.py::test_edit_based_on_an_old_revision_is_refused PASSED
tests/test_packs.py::test_editing_in_the_library_adds_a_revision PASSED
tests/test_packs.py::test_edit_cannot_save_an_invalid_pack PASSED
tests/test_packs.py::test_view_and_check_of_an_unsaved_file_store_nothing PASSED
tests/test_packs.py::test_delete_all_refuses_while_installed_and_says_why PASSED
tests/test_packs.py::test_uninstall_flow PASSED
tests/test_packs.py::test_library_ids_cannot_walk_out_of_the_library PASSED
tests/test_packs.py::test_download_is_the_pack_itself PASSED
tests/test_packs.py::test_parse_reports_graylogs_errors PASSED
tests/test_packs.py::test_start_streams_takes_only_real_ids PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[recipient] PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[http url] PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[api key] PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[wrapped password] PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[webhook] PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[mail in a widget query] PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[password in rule source] PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[user:pass in a url] PASSED
tests/test_packs.py::test_sensitive_values_are_found_and_can_be_removed[bearer token] PASSED
tests/test_packs.py::test_a_mask_never_shows_the_secret PASSED
tests/test_packs.py::test_things_that_only_look_sensitive_do_not_block[grok pattern after password=-data0] PASSED
tests/test_packs.py::test_things_that_only_look_sensitive_do_not_block[off is not a credential-data1] PASSED
tests/test_packs.py::test_things_that_only_look_sensitive_do_not_block[a parameter reference-data2] PASSED
tests/test_packs.py::test_things_that_only_look_sensitive_do_not_block[a field named token in a list-data3] PASSED
tests/test_packs.py::test_graylogs_own_default_packs_are_not_flagged PASSED
tests/test_packs.py::test_a_lookalike_of_a_public_host_is_still_flagged PASSED
tests/test_packs.py::test_removing_a_notification_also_unhooks_event_definitions PASSED
tests/test_packs.py::test_nothing_sensitive_leaves_without_a_decision PASSED
tests/test_packs.py::test_the_list_flags_a_sensitive_pack PASSED
tests/test_packs.py::test_63_download_loses_exactly_what_63_rejects PASSED
tests/test_packs.py::test_70_download_loses_what_70_rejects_and_keeps_the_rest PASSED
tests/test_packs.py::test_the_newest_target_changes_only_the_version_claims PASSED
tests/test_packs.py::test_no_target_older_than_63 PASSED
tests/test_packs.py::test_srv_catalog_covers_this_features_messages PASSED
tests/test_packs.py::test_dashboard_preview_shows_queries_in_our_own_box_not_the_browser_tooltip PASSED
tests/test_packs.py::test_the_pages_list_every_published_pack PASSED
tests/test_page_titles.py::test_every_page_has_a_title PASSED
tests/test_page_titles.py::test_titles_are_icon_and_text PASSED
tests/test_page_titles.py::test_no_description_line_under_a_title PASSED
tests/test_page_titles.py::test_the_sidebar_foot_shows_who_is_signed_in_and_a_logout_button PASSED
tests/test_password_autocomplete.py::test_login_and_main_page_password_fields_disable_autocomplete PASSED
tests/test_password_autocomplete.py::test_login_form_itself_disables_autocomplete PASSED
tests/test_perf_cluster_metrics.py::test_many_names_are_asked_in_parts PASSED
tests/test_perf_cluster_metrics.py::test_a_node_left_out_is_asked_again_with_fewer_and_nothing_is_counted_twice PASSED
tests/test_perf_cluster_metrics.py::test_a_node_that_never_answers_stays_out_and_the_budget_stops_it 2026-12-30T03:24:06.655003Z [info     ] Not all metrics read in time   of=500 read=0
PASSED
tests/test_perf_cluster_metrics.py::test_a_slow_lookup_that_is_rarely_called_is_not_the_cause PASSED
tests/test_perf_cluster_metrics.py::test_single_ones_are_in_the_page_the_pdf_and_the_text_for_the_model PASSED
tests/test_perf_covered_ranges.py::test_null_spans_cache_gives_identical_results PASSED
tests/test_perf_covered_ranges.py::test_string_merge_equals_datetime_merge_on_noncanonical_rows PASSED
tests/test_perf_covered_ranges.py::test_scheduled_run_pattern_stays_fast_at_scale PASSED
tests/test_perf_covered_ranges.py::test_zero_chunk_duration_cannot_hang_the_export PASSED
tests/test_perf_covered_ranges.py::test_jobs_table_has_a_polling_index_and_prune 2026-12-30T03:24:22.929900Z [info     ] Pruned old job-history rows    deleted=2 keep_days=365
PASSED
tests/test_phone_layout.py::test_the_phone_block_is_last_in_the_stylesheet_loaded_last PASSED
tests/test_phone_layout.py::test_the_phone_check_is_in_the_repo_and_the_checklist PASSED
tests/test_phone_layout.py::test_untranslated_text_is_not_painted PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * 0-0 0 * * 6] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * 7-0 0 * * 6] PASSED
tests/test_posix_cron.py::test_dow_translation[0 3 1-7 * 6-0 3 1-7 * 5] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * 1-0 0 * * 0] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * 1-5-0 0 * * 0-4] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * 0,3,6-0 0 * * 6,2,5] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * 5-1-0 0 * * 4-6,0] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * 5-2-0 0 * * 4-6,0-1] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * 6-0-0 0 * * 5-6] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * sat-0 0 * * sat] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * mon-fri-0 0 * * mon-fri] PASSED
tests/test_posix_cron.py::test_dow_translation[0 0 * * *-0 0 * * *] PASSED
tests/test_posix_cron.py::test_dow_translation[0 */6 * * *-0 */6 * * *] PASSED
tests/test_posix_cron.py::test_dow_translation[0 3 * * *-0 3 * * *] PASSED
tests/test_posix_cron.py::test_non_5_field_passthrough PASSED
tests/test_posix_cron.py::test_real_dow_alignment PASSED
tests/test_posix_cron.py::test_weekly_sunday_midnight PASSED
tests/test_preflight_conflicts.py::test_intra_archive_conflict PASSED
tests/test_preflight_conflicts.py::test_cross_conflict_actual_mapping PASSED
tests/test_preflight_conflicts.py::test_string_only_no_target_mapping_not_pinned PASSED
tests/test_preflight_conflicts.py::test_mixed_scenario PASSED
tests/test_preflight_conflicts.py::TestFieldLimitAutoRaise::test_sizing_floor_and_headroom PASSED
tests/test_preflight_conflicts.py::TestFieldLimitAutoRaise::test_template_body_carries_the_computed_limit 2026-12-30T03:24:23.168818Z [info     ] Field limit applied to existing indices limit=30518 pattern=jt_restored_*
2026-12-30T03:24:23.169063Z [info     ] Bulk index template installed  pattern=jt_restored_* pinned_fields=1 template=jt_restored_template
PASSED
tests/test_preflight_conflicts.py::TestFieldLimitAutoRaise::test_rejected_limit_is_doubled_once_not_aborted 2026-12-30T03:24:23.181740Z [warning  ] Template rejected at field limit — retrying doubled limit=10000 retry=20000 template=jt_restored_template
2026-12-30T03:24:23.184053Z [info     ] Field limit applied to existing indices limit=20000 pattern=jt_restored_*
2026-12-30T03:24:23.184326Z [info     ] Bulk index template installed  pattern=jt_restored_* pinned_fields=1 template=jt_restored_template
PASSED
tests/test_published_privacy.py::test_the_published_tree_is_there PASSED
tests/test_published_privacy.py::test_no_customer_or_site_name_in_any_published_file PASSED
tests/test_published_privacy.py::test_no_public_ip_address_but_examples PASSED
tests/test_published_privacy.py::test_no_e_mail_address_but_examples_and_our_own PASSED
tests/test_published_privacy.py::test_every_owner_field_in_every_published_json_is_admin_or_empty PASSED
tests/test_published_privacy.py::test_the_checks_are_not_blind[customer-name] PASSED
tests/test_published_privacy.py::test_the_checks_are_not_blind[customer-name-with-digits] PASSED
tests/test_published_privacy.py::test_the_checks_are_not_blind[e-mail] PASSED
tests/test_published_privacy.py::test_the_checks_are_not_blind[public-ip] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[message:pve-01-message:"pve-01"-phrase] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[pve-01-"pve-01"-phrase] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[message:pve\\-01-message:"pve-01"-phrase] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[message:(pve-01 OR "a-b")-message:("pve-01" OR "a-b")-phrase] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[-message:x-y--message:"x-y"-phrase] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[timestamp:[now-1h TO now-30m] AND message:a-b-timestamp:[now-1h TO now-30m] AND message:"a-b"-phrase] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[message:*ixgbe*-message:ixgbe*-leading] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[*ixgbe-ixgbe*-leading] PASSED
tests/test_query_fixes.py::test_full_text_terms_are_written_correctly[source:pve-02 AND (application_name:ixgbe OR message:*ixgbe*)-source:pve-02 AND (application_name:ixgbe OR message:ixgbe*)-leading] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[source:(pve-01 OR pve-02 OR pve-03) AND _exists_:vmid] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[source:*web*] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[message:"pve-01"] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[user_name:/ja-son.*/] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[x-forwarded-for:1.2.3.4] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[message:pve-0*] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[message:*] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[*] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[timestamp:[now-1h TO now]] PASSED
tests/test_query_fixes.py::test_everything_else_is_left_alone[vmid:105] PASSED
tests/test_query_fixes.py::test_a_site_that_allows_leading_wildcards_keeps_them PASSED
tests/test_query_fixes.py::test_the_keyword_refusal_suggests_a_regex PASSED
tests/test_query_fixes.py::test_aggregate_never_counts_a_full_text_field PASSED
tests/test_query_fixes.py::test_the_rewrite_is_recorded_for_the_query_list_and_the_link PASSED
tests/test_query_fixes.py::test_timestamp_ranges_are_written_the_way_graylog_reads_them[source:pve-02 AND timestamp:[2026-12-03 02:20:00 TO 2026-12-03 04:00:00]-source:pve-02 AND timestamp:["2026-12-03 02:20:00.000" TO "2026-12-03 04:00:00.000"]] PASSED
tests/test_query_fixes.py::test_timestamp_ranges_are_written_the_way_graylog_reads_them[timestamp:["2026-12-03T02:20:00Z" TO "2026-12-03T04:00"]-timestamp:["2026-12-03 02:20:00.000" TO "2026-12-03 04:00:00.000"]] PASSED
tests/test_query_fixes.py::test_timestamp_ranges_are_written_the_way_graylog_reads_them[timestamp:[2026-12-03 TO 2026-12-04]-timestamp:["2026-12-03 00:00:00.000" TO "2026-12-04 23:59:59.999"]] PASSED
tests/test_query_fixes.py::test_timestamp_ranges_are_written_the_way_graylog_reads_them[timestamp:[2026-12-03 TO 2026-12-04}-timestamp:["2026-12-03 00:00:00.000" TO "2026-12-04 00:00:00.000"}] PASSED
tests/test_query_fixes.py::test_good_or_other_ranges_are_left_alone[timestamp:["2026-12-04 04:15:00.000" TO "2026-12-04 05:00:00.000"]] PASSED
tests/test_query_fixes.py::test_good_or_other_ranges_are_left_alone[timestamp:[now-1h TO now-30m]] PASSED
tests/test_query_fixes.py::test_good_or_other_ranges_are_left_alone[created:[2026-12-03 TO 2026-12-04]] PASSED
tests/test_query_fixes.py::test_compound_relative_times_are_read PASSED
tests/test_query_fixes.py::test_a_metric_or_sort_in_stray_quotes_still_runs PASSED
tests/test_query_fixes.py::test_more_than_three_groupings_keep_the_first_three PASSED
tests/test_query_fixes.py::test_a_condition_written_as_a_grouping_goes_into_the_query PASSED
tests/test_query_fixes.py::test_an_argument_the_tool_does_not_take_is_left_out_but_a_misspelt_one_is_refused 2026-12-30T03:24:50.392995Z [info     ] Field list unavailable for the zero-result check error='All connection attempts failed'
PASSED
tests/test_query_fixes.py::test_a_leading_wildcard_on_a_keyword_field_becomes_a_regex[source:*web*-source:/.*web.*/] PASSED
tests/test_query_fixes.py::test_a_leading_wildcard_on_a_keyword_field_becomes_a_regex[application_name:*imbra*-application_name:/.*imbra.*/] PASSED
tests/test_query_fixes.py::test_a_leading_wildcard_on_a_keyword_field_becomes_a_regex[vendor_mail_to:*@example.com-vendor_mail_to:/.*\\@example\\.com/] PASSED
tests/test_query_fixes.py::test_a_leading_wildcard_on_a_keyword_field_becomes_a_regex[url:*/remote.php*-url:/.*\\/remote\\.php.*/] PASSED
tests/test_query_fixes.py::test_a_leading_wildcard_on_a_keyword_field_becomes_a_regex[source:(*web* OR db-01)-source:(/.*web.*/ OR db-01)] PASSED
tests/test_query_fixes.py::test_a_leading_wildcard_on_a_keyword_field_becomes_a_regex[source:*\\-01-source:/.*-01/] PASSED
tests/test_query_fixes.py::test_no_regex_where_it_is_not_needed_or_the_field_is_not_known_as_text[source:web*] PASSED
tests/test_query_fixes.py::test_no_regex_where_it_is_not_needed_or_the_field_is_not_known_as_text[vmid:*05] PASSED
tests/test_query_fixes.py::test_no_regex_where_it_is_not_needed_or_the_field_is_not_known_as_text[unknown_field:*x*] PASSED
tests/test_query_fixes.py::test_no_regex_where_it_is_not_needed_or_the_field_is_not_known_as_text[source:*] PASSED
tests/test_query_fixes.py::test_a_wildcard_on_a_number_field_gets_the_range_advice PASSED
tests/test_query_fixes.py::test_a_text_field_the_type_list_missed_is_handled_after_one_refresh 2026-12-30T03:24:50.709244Z [info     ] Data Node list not readable    error='All connection attempts failed'
2026-12-30T03:24:50.805471Z [info     ] Graylog field list not readable; bare words left as they are error='All connection attempts failed' server=http://127.0.0.1:1
2026-12-30T03:24:50.910827Z [info     ] Graylog field types not readable; message and full_message treated as full text error='All connection attempts failed' server=http://127.0.0.1:1
PASSED
tests/test_query_fixes.py::test_too_many_rows_together_coarsen_the_time_step_instead_of_failing 2026-12-30T03:24:51.083482Z [info     ] Data Node list not readable    error='All connection attempts failed'
2026-12-30T03:24:51.208510Z [info     ] Graylog field list not readable; bare words left as they are error='All connection attempts failed' server=http://127.0.0.1:1
2026-12-30T03:24:51.318609Z [info     ] Graylog field types not readable; message and full_message treated as full text error='All connection attempts failed' server=http://127.0.0.1:1
PASSED
tests/test_query_fixes.py::test_a_sort_on_a_grouping_field_orders_the_rows 2026-12-30T03:24:51.419612Z [info     ] AI tool failed                 channel=chat error='sort: one of the metrics or group_by fields and asc|desc, e.g. "count desc", "card:user_name desc" or "destination_port asc"' tool=aggregate
PASSED
tests/test_query_patterns.py::test_an_anchored_regex_is_refused_with_the_form_that_works PASSED
tests/test_query_patterns.py::test_a_pattern_on_a_number_field_is_refused PASSED
tests/test_query_patterns.py::test_a_leading_wildcard_goes_through_when_this_graylog_allows_it PASSED
tests/test_query_patterns.py::test_an_unknown_name_is_looked_up_by_prefix_before_a_regex PASSED
tests/test_query_patterns.py::test_find_fields_says_how_each_field_is_searched PASSED
tests/test_query_patterns.py::test_the_model_is_told_the_measured_rules_up_front PASSED
tests/test_recent_fixes.py::test_notification_timestamp_uses_local_tz PASSED
tests/test_recent_fixes.py::test_notification_test_endpoint_uses_local_tz PASSED
tests/test_recent_fixes.py::test_retention_default_is_3_years PASSED
tests/test_recent_fixes.py::test_datanode_detection_in_servers_endpoint PASSED
tests/test_recent_fixes.py::test_datanode_warning_i18n_in_files PASSED
tests/test_recent_fixes.py::test_schedule_opensearch_mode_display PASSED
tests/test_recent_fixes.py::test_import_modal_datanode_warning PASSED
tests/test_recent_fixes.py::test_export_mode_datanode_warning PASSED
tests/test_recent_fixes.py::test_config_example_retention_1095 PASSED
tests/test_recent_fixes.py::test_notify_discord_correct_args PASSED
tests/test_recent_fixes.py::test_notify_test_endpoint_correct_args PASSED
tests/test_repo_structure.py::test_pyproject_at_root PASSED
tests/test_repo_structure.py::test_glogarch_package_at_root PASSED
tests/test_repo_structure.py::test_deploy_files_exist PASSED
tests/test_repo_structure.py::test_readme_files_exist PASSED
tests/test_repo_structure.py::test_changelog_files_exist PASSED
tests/test_repo_structure.py::test_config_docs_exist PASSED
tests/test_repo_structure.py::test_no_src_directory PASSED
tests/test_repo_structure.py::test_github_glogarch_matches_source PASSED
tests/test_repo_structure.py::test_github_scripts_match_source PASSED
tests/test_repo_structure.py::test_the_defect_log_is_not_published PASSED
tests/test_report_adhoc_range.py::test_saved_settings_behave_as_before_without_a_one_off_range PASSED
tests/test_report_adhoc_range.py::test_a_one_off_range_overrides_widget_times_and_midnight_snap PASSED
tests/test_report_adhoc_range.py::test_naive_values_are_read_in_the_server_timezone_and_aware_values_kept PASSED
tests/test_report_adhoc_range.py::test_an_inverted_or_partial_range_is_ignored_not_applied PASSED
tests/test_report_adhoc_range.py::test_generate_passes_the_range_for_this_run_and_never_saves_it 2026-12-30T03:24:52.333272Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:24:52.334438Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:24:52.396836Z [info     ] Audit                          action=report_generate detail='report=weekly' ip=testclient user=localadmin
PASSED
tests/test_report_adhoc_range.py::test_generate_without_a_body_uses_the_saved_settings 2026-12-30T03:24:53.880724Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:24:53.881682Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:24:53.943554Z [info     ] Audit                          action=report_generate detail='report=weekly' ip=testclient user=localadmin
PASSED
tests/test_report_adhoc_range.py::test_invalid_one_off_ranges_are_rejected_before_anything_runs[body0-only one bound] 2026-12-30T03:24:54.726396Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:24:54.727560Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_report_adhoc_range.py::test_invalid_one_off_ranges_are_rejected_before_anything_runs[body1-inverted] 2026-12-30T03:24:56.058815Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:24:56.060544Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_report_adhoc_range.py::test_invalid_one_off_ranges_are_rejected_before_anything_runs[body2-unparseable] 2026-12-30T03:24:57.409338Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:24:57.410196Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_report_adhoc_range.py::test_invalid_one_off_ranges_are_rejected_before_anything_runs[body3-wider than 400 days] 2026-12-30T03:24:58.652552Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:24:58.653745Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_report_bigrange.py::TestCoarsening::test_exploding_fixed_interval_is_coarsened_and_recorded PASSED
tests/test_report_bigrange.py::TestCoarsening::test_widget_config_schema_is_also_understood PASSED
tests/test_report_bigrange.py::TestCoarsening::test_auto_interval_is_left_alone PASSED
tests/test_report_bigrange.py::TestCoarsening::test_interval_that_fits_is_untouched PASSED
tests/test_report_bigrange.py::TestCoarsening::test_input_is_not_mutated PASSED
tests/test_report_bigrange.py::TestCoarsening::test_zh_note_uses_taiwan_wording PASSED
tests/test_report_bigrange.py::TestMergeEligibility::test_search_definition_series_schema_is_understood PASSED
tests/test_report_bigrange.py::TestMergeEligibility::test_exact_functions_are_mergeable PASSED
tests/test_report_bigrange.py::TestMergeEligibility::test_any_inexact_function_refuses_the_whole_search_type PASSED
tests/test_report_bigrange.py::TestMergeEligibility::test_empty_series_is_not_mergeable PASSED
tests/test_report_bigrange.py::TestSliceWindows::test_covers_the_window_disjointly PASSED
tests/test_report_bigrange.py::TestSliceWindows::test_empty_window_yields_nothing PASSED
tests/test_report_bigrange.py::TestPivotMerge::test_time_rows_concatenate_chronologically PASSED
tests/test_report_bigrange.py::TestPivotMerge::test_same_term_key_sums_counts_exactly PASSED
tests/test_report_bigrange.py::TestPivotMerge::test_min_and_max_merge_by_their_own_semantics PASSED
tests/test_report_bigrange.py::TestPivotMerge::test_effective_timerange_spans_all_slices PASSED
tests/test_report_bigrange.py::TestPivotMerge::test_empty_slices_are_skipped PASSED
tests/test_report_bigrange.py::TestMessageMerge::test_newest_n_overall PASSED
tests/test_report_deps_browser_build.py::test_an_older_build_is_not_mistaken_for_the_needed_one PASSED
tests/test_report_deps_browser_build.py::test_the_needed_build_already_present_is_skipped PASSED
tests/test_report_deps_browser_build.py::test_nothing_is_removed_when_the_install_fails PASSED
tests/test_report_deps_browser_build.py::test_no_presence_check_by_directory_name_alone PASSED
tests/test_report_deps_browser_build.py::test_helpers_never_abort_a_set_e_caller PASSED
tests/test_report_footer.py::test_a_long_title_stops_before_the_time PASSED
tests/test_report_footer.py::test_a_title_that_fits_is_unchanged PASSED
tests/test_report_incomplete_notice.py::test_note_section_actually_renders PASSED
tests/test_report_incomplete_notice.py::test_note_description_is_not_duplicated PASSED
tests/test_report_incomplete_notice.py::test_incomplete_text_names_the_cause_and_the_remedy PASSED
tests/test_report_incomplete_notice.py::test_search_wait_is_configurable_not_hardcoded PASSED
tests/test_report_incomplete_notice.py::test_timeout_marks_the_run_incomplete PASSED
tests/test_report_incomplete_notice.py::test_axis_clamp_still_protects_sparse_widgets PASSED
tests/test_report_ja.py::test_every_zh_branch_in_the_report_package_also_handles_japanese PASSED
tests/test_report_ja.py::test_string_tables_have_japanese_for_every_english_key[builder._I18N] PASSED
tests/test_report_ja.py::test_string_tables_have_japanese_for_every_english_key[generator._TXT] PASSED
tests/test_report_ja.py::test_archive_summary_labels_have_japanese_for_every_english_key PASSED
tests/test_report_ja.py::test_time_span_and_row_count_wording PASSED
tests/test_report_ja.py::test_range_label_states_the_requested_window_in_japanese PASSED
tests/test_report_ja.py::test_incomplete_warning_and_rebuild_description PASSED
tests/test_report_ja.py::test_interval_coarsening_note_in_japanese PASSED
tests/test_report_ja.py::test_japanese_report_html_uses_a_japanese_face_first PASSED
tests/test_report_ja.py::test_band_and_watermark_font_prefers_japanese_faces_when_present PASSED
tests/test_report_ja.py::test_japanese_band_text_does_not_embed_a_whole_font MuPDF error: format error: Reserved charstring byte c=0x0

PASSED
tests/test_report_ja.py::test_toc_entry_points_at_the_heading_not_a_sentence_that_mentions_it PASSED
tests/test_report_ja.py::test_archive_summary_counts_archives PASSED
tests/test_report_ja.py::test_report_form_offers_japanese_and_new_reports_follow_the_ui PASSED
tests/test_report_progress.py::test_rebuild_accepts_a_progress_callback PASSED
tests/test_report_progress.py::test_slicing_loop_reports_each_finished_slice PASSED
tests/test_report_progress.py::test_generator_threads_the_callback_into_the_rebuild PASSED
tests/test_report_progress.py::test_progress_callback_writes_columns_update_job_accepts PASSED
tests/test_report_progress.py::test_progress_never_claims_100_before_the_pdf_is_written PASSED
tests/test_report_progress.py::test_both_callers_pass_job_id PASSED
tests/test_report_progress.py::test_progress_never_goes_backwards_across_dashboards 2026-12-30T03:25:13.408044Z [info     ] Report generated               by=manual bytes=41235 emailed=False report=p
PASSED
tests/test_report_progress.py::test_sidebar_does_not_force_reports_to_an_indeterminate_bar PASSED
tests/test_report_table_fit.py::test_the_fit_runs_after_fonts_and_before_the_pdf PASSED
tests/test_report_table_fit.py::test_wide_tables_fit_their_card_and_narrow_ones_are_left_alone PASSED
tests/test_report_table_fit.py::test_a_wide_message_list_puts_its_long_fields_on_a_line_under_each_record PASSED
tests/test_report_table_fit.py::test_short_values_and_headers_are_not_split_inside_a_word PASSED
tests/test_report_table_fit.py::test_an_entry_and_its_second_line_stay_on_one_page PASSED
tests/test_reports.py::test_build_html_contains_cover_and_charts PASSED
tests/test_reports.py::test_chart_helpers_shapes PASSED
tests/test_reports.py::test_report_db_crud PASSED
tests/test_reports.py::test_archive_summary_sections_from_db PASSED
tests/test_reports.py::test_render_pdf_if_engine_available PASSED
tests/test_reports.py::test_time_pivot_sorts_and_zero_fills_modest_range PASSED
tests/test_reports.py::test_time_pivot_first_bucket_rounds_before_eff_from PASSED
tests/test_reports.py::test_time_pivot_clamps_when_eff_far_wider_than_data PASSED
tests/test_reports.py::test_time_pivot_tz_mismatch_never_raises PASSED
tests/test_reports.py::test_empty_non_count_metric_is_no_data_not_phantom PASSED
tests/test_reports.py::test_empty_count_metric_uses_total PASSED
tests/test_reports.py::test_empty_table_renders_no_phantom_row PASSED
tests/test_reports.py::test_pie_caps_to_others_preserving_total PASSED
tests/test_reports.py::test_heatmap_reverse_scale_inverts PASSED
tests/test_reports.py::test_empty_column_pivot_value_labeled_not_blank PASSED
tests/test_reports.py::test_null_rowpivot_value_does_not_shift_columns PASSED
tests/test_reports.py::TestCategoryAxisLabels::test_terms_bar_labels_every_category PASSED
tests/test_reports.py::TestCategoryAxisLabels::test_time_bar_keeps_the_thinned_axis PASSED
tests/test_reports.py::TestCategoryAxisLabels::test_horizontal_terms_bar_labels_every_category PASSED
tests/test_reports.py::TestCategoryAxisLabels::test_categorical_line_and_scatter_label_every_point PASSED
tests/test_reports.py::TestCategoryAxisLabels::test_time_line_keeps_thinned_axis PASSED
tests/test_reports.py::TestReportHonestyCaptions::test_requested_window_is_stated_when_data_covers_less PASSED
tests/test_reports.py::TestReportHonestyCaptions::test_no_warning_when_requested_matches_data PASSED
tests/test_reports.py::TestReportHonestyCaptions::test_table_always_states_the_total_row_count PASSED
tests/test_reports.py::test_a_drawing_taller_than_a_page_stays_on_one_page_with_its_title PASSED
tests/test_reports.py::test_several_slices_of_a_long_page_keep_their_page_breaks PASSED
tests/test_reports.py::test_a_value_without_a_neighbour_is_drawn_as_a_point[data0-want0] PASSED
tests/test_reports.py::test_a_value_without_a_neighbour_is_drawn_as_a_point[data1-want1] PASSED
tests/test_reports.py::test_a_value_without_a_neighbour_is_drawn_as_a_point[data2-want2] PASSED
tests/test_reports.py::test_a_value_without_a_neighbour_is_drawn_as_a_point[data3-0] PASSED
tests/test_reports.py::test_a_value_without_a_neighbour_is_drawn_as_a_point[data4-0] PASSED
tests/test_reports.py::test_a_value_without_a_neighbour_is_drawn_as_a_point[data5-0] PASSED
tests/test_reports_enabled.py::test_the_switch_turns_the_schedule_off_and_on 2026-12-30T03:25:34.797630Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:34.798640Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:25:34.841443Z [info     ] Audit                          action=report_disabled detail='report=daily' ip=testclient user=localadmin
2026-12-30T03:25:34.874765Z [info     ] Audit                          action=report_enabled detail='report=daily' ip=testclient user=localadmin
PASSED
tests/test_reports_enabled.py::test_unknown_report_and_bad_value 2026-12-30T03:25:35.877549Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:35.878451Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_reports_enabled.py::test_a_save_without_the_state_keeps_it 2026-12-30T03:25:36.578858Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:36.580175Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:25:36.623194Z [info     ] Audit                          action=report_saved detail='report=r' ip=testclient user=localadmin
PASSED
tests/test_reports_enabled.py::test_the_list_has_the_switch_and_no_beta PASSED
tests/test_reports_poll.py::test_the_reports_page_polls_its_lists PASSED
tests/test_retention_estimate.py::test_basic_estimate_months PASSED
tests/test_retention_estimate.py::test_trailing_z_and_micros_parse PASSED
tests/test_retention_estimate.py::test_span_too_short_not_available PASSED
tests/test_retention_estimate.py::test_no_data_not_available PASSED
tests/test_retention_estimate.py::test_alert_threshold_semantics PASSED
tests/test_retry_import_ui.py::test_import_dialog_lives_only_on_the_archives_page PASSED
tests/test_retry_import_ui.py::test_retry_from_job_history_goes_to_the_archives_page PASSED
tests/test_retry_import_ui.py::test_retry_prefills_the_job_target_before_the_autofill PASSED
tests/test_retry_import_ui.py::test_gelf_never_forwards_the_message_id PASSED
tests/test_retry_import_ui.py::test_retry_messages_exist_with_their_placeholders PASSED
tests/test_retry_import_ui.py::test_retry_mode_follows_what_reached_the_target PASSED
tests/test_rule_draft.py::test_a_good_rule_comes_back_checked PASSED
tests/test_rule_draft.py::test_unknown_field_goes_back_to_the_model PASSED
tests/test_rule_draft.py::test_what_stays_wrong_is_said_not_hidden PASSED
tests/test_rule_draft.py::test_the_rules_own_checks_and_graylogs_apply PASSED
tests/test_rule_draft.py::test_minutes_written_as_seconds[\u540c\u4e00\u500b\u4f86\u6e90\u4f4d\u5740 10 \u5206\u9418\u5167\u767b\u5165\u5931\u6557-600-True] PASSED
tests/test_rule_draft.py::test_minutes_written_as_seconds[10 failures within 10 minutes-10-False] PASSED
tests/test_rule_draft.py::test_minutes_written_as_seconds[within 1 hour-60-False] PASSED
tests/test_rule_draft.py::test_minutes_written_as_seconds[within one hour-60-False] PASSED
tests/test_rule_draft.py::test_minutes_written_as_seconds[10 \u5206\u9418\u5167\u6216 10 \u5c0f\u6642\u5167-600-False] PASSED
tests/test_rule_draft.py::test_minutes_written_as_seconds[30\u5206\u4ee5\u5185\u306b5\u53f0-1800-True] PASSED
tests/test_rule_draft.py::test_minutes_written_as_seconds[2 \u6642\u9593\u4ee5\u5185-120-False] PASSED
tests/test_rule_draft.py::test_a_window_in_seconds_goes_back PASSED
tests/test_rule_draft.py::test_full_text_field_cannot_be_the_entity PASSED
tests/test_rule_draft.py::test_values_are_looked_up_for_existing_fields_only PASSED
tests/test_rule_draft.py::test_looking_up_ends PASSED
tests/test_rule_draft.py::test_cannot_is_an_answer PASSED
tests/test_rule_draft.py::test_text_limits[] PASSED
tests/test_rule_draft.py::test_text_limits[short] PASSED
tests/test_rule_draft.py::test_text_limits[xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx] PASSED
tests/test_rule_draft.py::test_garbage_never_becomes_a_rule PASSED
tests/test_rule_draft.py::test_token_limit_stops_the_draft PASSED
tests/test_rule_draft.py::test_query_fields[event_outcome:failure AND NOT source_ip:"10.0.0.1"-want0] PASSED
tests/test_rule_draft.py::test_query_fields[message:"user: root" AND url_path:/a:b\\/c/-want1] PASSED
tests/test_rule_draft.py::test_query_fields[_exists_:user_name AND a.b:[1 TO 2]-want2] PASSED
tests/test_rule_draft.py::test_query_fields[time:2026\\:10 AND ts:>=5-want3] PASSED
tests/test_rule_draft.py::test_parse_reads_fences_and_a_bare_rule PASSED
tests/test_rule_draft.py::test_field_list_is_bounded_and_keeps_the_sites_own PASSED
tests/test_rule_draft.py::test_off_without_ai 2026-12-30T03:25:38.615157Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_off_without_ai0/config.yaml database=/dev/shm/jtp/full/test_off_without_ai0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:25:38.618038Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:25:38.618769Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:25:38.619802Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:25:38.621107Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:25:38.622512Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:25:38.623221Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:25:38.628733Z [info     ] Scheduler started
2026-12-30T03:25:38.629764Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:25:38.630358Z [info     ] API Audit disabled
2026-12-30T03:25:38.661291Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:25:38.764071Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:38.765057Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED2026-12-30T03:25:38.820986Z [info     ] API Audit listener stopped
2026-12-30T03:25:38.822350Z [info     ] Scheduler stopped

tests/test_rule_draft.py::test_draft_through_the_api_saves_nothing 2026-12-30T03:25:39.366039Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_draft_through_the_api_sav0/config.yaml database=/dev/shm/jtp/full/test_draft_through_the_api_sav0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:25:39.368432Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:25:39.371230Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:25:39.373965Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:25:39.375209Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:25:39.376028Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:25:39.376653Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:25:39.379999Z [info     ] Scheduler started
2026-12-30T03:25:39.380417Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:25:39.380597Z [info     ] API Audit disabled
2026-12-30T03:25:39.395845Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:25:39.567177Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:39.568260Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:25:39.602315Z [info     ] Audit                          action=security_corr_drafted detail='lang=en text=One address fails to log in to many accounts and then gets in' ip=testclient user=localadmin
PASSED2026-12-30T03:25:39.999049Z [info     ] API Audit listener stopped
2026-12-30T03:25:40.002805Z [info     ] Scheduler stopped

tests/test_rule_draft.py::test_stop_and_failure 2026-12-30T03:25:40.570367Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_stop_and_failure0/config.yaml database=/dev/shm/jtp/full/test_stop_and_failure0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:25:40.571936Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:25:40.572430Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:25:40.572792Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:25:40.573422Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:25:40.573956Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:25:40.574459Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:25:40.577072Z [info     ] Scheduler started
2026-12-30T03:25:40.577449Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:25:40.577605Z [info     ] API Audit disabled
2026-12-30T03:25:40.603855Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:25:40.685726Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:40.686678Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:25:40.708755Z [info     ] Audit                          action=security_corr_drafted detail='lang=en text=One address fails to log in to many accounts and then gets in' ip=testclient user=localadmin
2026-12-30T03:25:40.717974Z [info     ] Audit                          action=security_corr_draft_stopped detail= ip=testclient user=localadmin
2026-12-30T03:25:40.737691Z [info     ] Audit                          action=security_corr_drafted detail='lang=en text=One address fails to log in to many accounts and then gets in' ip=testclient user=localadmin
PASSED2026-12-30T03:25:40.752172Z [info     ] API Audit listener stopped
2026-12-30T03:25:40.753979Z [info     ] Scheduler stopped

tests/test_sanitize.py::test_none_passthrough PASSED
tests/test_sanitize.py::test_password_url_style PASSED
tests/test_sanitize.py::test_password_json_style PASSED
tests/test_sanitize.py::test_token_redaction PASSED
tests/test_sanitize.py::test_basic_auth_header PASSED
tests/test_sanitize.py::test_bearer_token PASSED
tests/test_sanitize.py::test_url_with_credentials PASSED
tests/test_sanitize.py::test_truncation PASSED
tests/test_sanitize.py::test_no_false_positive PASSED
tests/test_sanitize.py::test_mixed_secrets PASSED
tests/test_sbom.py::test_parse_requirement_extras_and_gate PASSED
tests/test_sbom.py::test_closure_follows_extras_skips_dev_and_absent PASSED
tests/test_sbom.py::test_closure_drops_requirements_whose_marker_does_not_hold PASSED
tests/test_sbom.py::test_missing_root_is_an_error_not_an_empty_sbom PASSED
tests/test_sbom.py::test_license_of[kw0-expected0] PASSED
tests/test_sbom.py::test_license_of[kw1-expected1] PASSED
tests/test_sbom.py::test_license_of[kw2-expected2] PASSED
tests/test_sbom.py::test_license_of[kw3-expected3] PASSED
tests/test_sbom.py::test_license_of[kw4-expected4] PASSED
tests/test_sbom.py::test_license_of[kw5-expected5] PASSED
tests/test_sbom.py::test_wheel_mode_lists_every_wheel_with_its_sha256_and_the_browser PASSED
tests/test_sbom.py::test_vendored_files_are_listed PASSED
tests/test_sbom.py::test_cyclonedx_shape_and_no_host_details PASSED
tests/test_sbom.py::test_cli_and_module_write_valid_json PASSED
tests/test_sbom.py::test_release_sbom_matches_this_version_and_lists_every_dependency PASSED
tests/test_sbom.py::test_offline_bundle_refuses_to_ship_without_an_sbom PASSED
tests/test_sbom.py::test_release_gate_generates_the_sbom PASSED
tests/test_scan_exclusions.py::test_every_tool_file_lists_the_same_paths PASSED
tests/test_scan_exclusions.py::test_gitattributes_marks_vendored_and_generated PASSED
tests/test_scan_exclusions.py::test_excluded_paths_exist_as_their_kind PASSED
tests/test_scan_exclusions.py::test_product_code_is_never_excluded PASSED
tests/test_scan_exclusions.py::test_a_dropped_line_is_caught[_sonar-sonar-project.properties] PASSED
tests/test_scan_exclusions.py::test_a_dropped_line_is_caught[_semgrep-.semgrepignore] PASSED
tests/test_scan_exclusions.py::test_a_dropped_line_is_caught[_snyk-.snyk] PASSED
tests/test_scan_exclusions.py::test_a_dropped_line_is_caught[_bandit-pyproject.toml] PASSED
tests/test_scan_exclusions.py::test_published_scripts_are_clean_for_a_third_party_bandit_run PASSED
tests/test_schedule_lock_skip.py::test_a_long_export_that_is_advancing_never_alerts 2026-12-30T03:25:46.317206Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=518394098 records_total=11579254477 schedule=auto-export skipped_in_a_row=1
2026-12-30T03:25:46.319343Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=527094098 records_total=11579254477 schedule=auto-export skipped_in_a_row=2
2026-12-30T03:25:46.321237Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=535794098 records_total=11579254477 schedule=auto-export skipped_in_a_row=3
2026-12-30T03:25:46.322830Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=544494098 records_total=11579254477 schedule=auto-export skipped_in_a_row=4
2026-12-30T03:25:46.324792Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=553194098 records_total=11579254477 schedule=auto-export skipped_in_a_row=5
2026-12-30T03:25:46.326578Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=561894098 records_total=11579254477 schedule=auto-export skipped_in_a_row=6
2026-12-30T03:25:46.328240Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=570594098 records_total=11579254477 schedule=auto-export skipped_in_a_row=7
2026-12-30T03:25:46.329784Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=579294098 records_total=11579254477 schedule=auto-export skipped_in_a_row=8
2026-12-30T03:25:46.331256Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=587994098 records_total=11579254477 schedule=auto-export skipped_in_a_row=9
2026-12-30T03:25:46.332448Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=596694098 records_total=11579254477 schedule=auto-export skipped_in_a_row=10
PASSED
tests/test_schedule_lock_skip.py::test_stale_lock_with_no_running_export_alerts 2026-12-30T03:25:46.337134Z [error    ] Scheduled export skipped 1 run(s) in a row and NO export is running — the per-server lock is stale and this schedule has stopped archiving. Restart jt-glogarch to clear it. error='Export already running' schedule=auto-export
2026-12-30T03:25:46.339053Z [error    ] Scheduled export skipped 2 run(s) in a row and NO export is running — the per-server lock is stale and this schedule has stopped archiving. Restart jt-glogarch to clear it. error='Export already running' schedule=auto-export
PASSED
tests/test_schedule_lock_skip.py::test_a_running_export_that_stops_advancing_alerts_differently 2026-12-30T03:25:46.344478Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=509694098 records_total=11579254477 schedule=auto-export skipped_in_a_row=1
2026-12-30T03:25:46.346253Z [error    ] Scheduled export skipped 2 run(s) and the running export has not advanced across 1 of them (still 509,694,098 records) — it may be wedged. job=54184933 schedule=auto-export
2026-12-30T03:25:46.347772Z [error    ] Scheduled export skipped 3 run(s) and the running export has not advanced across 2 of them (still 509,694,098 records) — it may be wedged. job=54184933 schedule=auto-export
2026-12-30T03:25:46.349246Z [error    ] Scheduled export skipped 4 run(s) and the running export has not advanced across 3 of them (still 509,694,098 records) — it may be wedged. job=54184933 schedule=auto-export
PASSED
tests/test_schedule_lock_skip.py::test_progress_resuming_clears_the_stalled_state 2026-12-30T03:25:46.354855Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=509694098 records_total=11579254477 schedule=auto-export skipped_in_a_row=1
2026-12-30T03:25:46.356934Z [error    ] Scheduled export skipped 2 run(s) and the running export has not advanced across 1 of them (still 509,694,098 records) — it may be wedged. job=54184933 schedule=auto-export
2026-12-30T03:25:46.358991Z [info     ] Previous export still running and advancing, skipping this scheduled run job=54184933 records_done=514694098 records_total=11579254477 schedule=auto-export skipped_in_a_row=3
2026-12-30T03:25:46.360899Z [error    ] Scheduled export skipped 4 run(s) and the running export has not advanced across 1 of them (still 514,694,098 records) — it may be wedged. job=54184933 schedule=auto-export
2026-12-30T03:25:46.362399Z [error    ] Scheduled export skipped 5 run(s) and the running export has not advanced across 2 of them (still 514,694,098 records) — it may be wedged. job=54184933 schedule=auto-export
PASSED
tests/test_schedule_lock_skip.py::test_working_export_message_never_says_nothing_is_archived PASSED
tests/test_schedule_lock_skip.py::test_stale_lock_message_tells_the_operator_to_restart PASSED
tests/test_schedule_overlap_guard.py::test_a_second_schedule_is_not_blocked_by_the_first 2026-12-30T03:25:46.439057Z [info     ] Archive coverage               days=30 gaps=0 servers=0
PASSED
tests/test_schedule_overlap_guard.py::test_the_same_schedule_still_does_not_overlap_itself 2026-12-30T03:25:46.447970Z [info     ] This export schedule is still running, skipping this run schedule=auto-export
2026-12-30T03:25:46.502432Z [info     ] Archive coverage               days=30 gaps=0 servers=0
PASSED
tests/test_schedule_running_visibility.py::test_list_running_jobs_finds_a_weeks_old_running_job PASSED
tests/test_schedule_running_visibility.py::test_schedule_dict_marks_running_and_drops_misleading_next_run PASSED
tests/test_schedule_running_visibility.py::test_source_without_schedule_name_is_ignored PASSED
tests/test_search_api.py::test_time_range_is_required PASSED
tests/test_search_api.py::test_time_range_must_be_ordered PASSED
tests/test_search_api.py::test_a_query_needs_a_term_or_a_filter PASSED
tests/test_search_api.py::test_terms_split_on_whitespace_and_are_anded PASSED
tests/test_search_api.py::test_field_filters_parse PASSED
tests/test_search_api.py::test_a_malformed_field_filter_is_rejected_not_ignored PASSED
tests/test_search_api.py::test_page_size_is_clamped_not_trusted PASSED
tests/test_search_api.py::test_a_non_numeric_limit_is_an_error PASSED
tests/test_search_api.py::test_plan_counts_without_opening_any_archive PASSED
tests/test_search_api.py::test_plan_rejects_a_bad_query_with_400 PASSED
tests/test_search_api.py::test_full_lifecycle_and_resume 2026-12-30T03:25:52.671082Z [info     ] Archive search starting        archives=3 filters=0 terms=1
2026-12-30T03:25:52.676716Z [info     ] Archive search finished        cancelled=False examined=25 hits=7 parsed=1 scanned=0 seconds=0.0 truncated=True
2026-12-30T03:25:52.723665Z [info     ] Archive search starting        archives=3 filters=0 terms=1
2026-12-30T03:25:52.729865Z [info     ] Archive search finished        cancelled=False examined=53 hits=7 parsed=2 scanned=1 seconds=0.0 truncated=True
2026-12-30T03:25:52.775272Z [info     ] Archive search starting        archives=3 filters=0 terms=1
2026-12-30T03:25:52.791806Z [info     ] Archive search finished        cancelled=False examined=41 hits=7 parsed=2 scanned=2 seconds=0.0 truncated=True
2026-12-30T03:25:52.828334Z [info     ] Archive search starting        archives=3 filters=0 terms=1
2026-12-30T03:25:52.832086Z [info     ] Archive search finished        cancelled=False examined=29 hits=7 parsed=1 scanned=2 seconds=0.0 truncated=True
2026-12-30T03:25:52.879772Z [info     ] Archive search starting        archives=3 filters=0 terms=1
2026-12-30T03:25:52.882978Z [info     ] Archive search finished        cancelled=False examined=40 hits=2 parsed=1 scanned=3 seconds=0.0 truncated=False
PASSED
tests/test_search_api.py::test_more_is_refused_while_still_running PASSED
tests/test_search_api.py::test_more_is_refused_once_the_range_is_exhausted 2026-12-30T03:25:52.912897Z [info     ] Archive search starting        archives=1 filters=0 terms=1
2026-12-30T03:25:52.914714Z [info     ] Archive search finished        cancelled=False examined=10 hits=5 parsed=1 scanned=1 seconds=0.0 truncated=False
PASSED
tests/test_search_api.py::test_retained_hits_are_capped 2026-12-30T03:25:52.984014Z [info     ] Archive search starting        archives=1 filters=0 terms=1
2026-12-30T03:25:52.986519Z [info     ] Archive search finished        cancelled=False examined=10 hits=10 parsed=1 scanned=1 seconds=0.0 truncated=False
PASSED
tests/test_search_api.py::test_unknown_search_is_404_not_a_crash PASSED
tests/test_search_api.py::test_old_searches_are_pruned PASSED
tests/test_search_api.py::test_search_yields_to_a_running_export PASSED
tests/test_search_api.py::test_the_backend_refuses_a_rangeless_search_even_if_the_button_is_bypassed PASSED
tests/test_search_api.py::test_plan_also_refuses_without_a_range PASSED
tests/test_search_api.py::test_every_refusal_carries_a_translatable_code PASSED
tests/test_search_api.py::test_archive_total_is_known_before_the_first_poll 2026-12-30T03:25:53.092882Z [info     ] Archive search starting        archives=4 filters=0 terms=1
2026-12-30T03:25:53.100238Z [info     ] Archive search finished        cancelled=False examined=40 hits=8 parsed=4 scanned=4 seconds=0.0 truncated=False
PASSED
tests/test_search_api.py::test_every_error_code_has_a_translation_in_both_languages PASSED
tests/test_search_api.py::test_a_quoted_phrase_is_one_term PASSED
tests/test_search_api.py::test_an_unbalanced_quote_is_not_an_error PASSED
tests/test_search_api.py::test_a_quoted_phrase_still_survives_the_byte_prefilter PASSED
tests/test_search_api.py::test_export_covers_every_page_not_just_the_first 2026-12-30T03:25:53.185000Z [info     ] Archive search (streaming) starting archives=3
2026-12-30T03:25:53.190788Z [info     ] Search export finished         fmt=csv rows=30 truncated=False
PASSED
tests/test_search_api.py::test_export_and_the_paged_screen_agree_on_what_matches 2026-12-30T03:25:53.201375Z [info     ] Archive search starting        archives=3 filters=0 terms=1
2026-12-30T03:25:53.206646Z [info     ] Archive search finished        cancelled=False examined=120 hits=30 parsed=3 scanned=3 seconds=0.0 truncated=False
2026-12-30T03:25:53.207162Z [info     ] Archive search (streaming) starting archives=3
PASSED
tests/test_search_api.py::test_export_reads_each_archive_exactly_once 2026-12-30T03:25:53.220988Z [info     ] Archive search (streaming) starting archives=3
2026-12-30T03:25:53.226365Z [info     ] Search export finished         fmt=jsonl rows=30 truncated=False
PASSED
tests/test_search_api.py::test_export_streams_rather_than_building_the_file 2026-12-30T03:25:53.240801Z [info     ] Archive search (streaming) starting archives=3
2026-12-30T03:25:53.248880Z [info     ] Search export finished         fmt=jsonl rows=30 truncated=False
PASSED
tests/test_search_api.py::test_export_truncation_is_marked_in_the_file 2026-12-30T03:25:53.259717Z [info     ] Archive search (streaming) starting archives=3
2026-12-30T03:25:53.261788Z [warning  ] Search export hit the row ceiling rows=5
2026-12-30T03:25:53.262039Z [info     ] Search export finished         fmt=csv rows=5 truncated=True
2026-12-30T03:25:53.262425Z [info     ] Archive search (streaming) starting archives=3
2026-12-30T03:25:53.264127Z [warning  ] Search export hit the row ceiling rows=5
2026-12-30T03:25:53.264373Z [info     ] Search export finished         fmt=jsonl rows=5 truncated=True
PASSED
tests/test_search_api.py::test_csv_starts_with_a_bom_and_a_header 2026-12-30T03:25:53.271992Z [info     ] Archive search (streaming) starting archives=1
2026-12-30T03:25:53.273466Z [info     ] Search export finished         fmt=csv rows=2 truncated=False
PASSED
tests/test_search_api.py::test_jsonl_keeps_every_field_and_names_its_archive 2026-12-30T03:25:53.281162Z [info     ] Archive search (streaming) starting archives=1
2026-12-30T03:25:53.282594Z [info     ] Search export finished         fmt=jsonl rows=2 truncated=False
PASSED
tests/test_search_api.py::test_export_rejects_an_unknown_format PASSED
tests/test_search_api.py::test_export_still_requires_a_time_range PASSED
tests/test_search_api.py::test_export_is_audited PASSED
tests/test_search_api.py::test_export_route_is_declared_before_the_id_route PASSED
tests/test_search_engine.py::test_the_written_archive_really_has_no_newlines PASSED
tests/test_search_engine.py::test_prefilter_finds_a_term_and_rejects_an_absent_one PASSED
tests/test_search_engine.py::test_prefilter_requires_every_needle PASSED
tests/test_search_engine.py::test_prefilter_is_case_insensitive PASSED
tests/test_search_engine.py::test_prefilter_finds_a_term_straddling_the_chunk_boundary PASSED
tests/test_search_engine.py::test_prefilter_never_under_selects_on_a_json_escaped_term PASSED
tests/test_search_engine.py::test_prefilter_treats_an_unreadable_archive_as_a_candidate 2026-12-30T03:25:53.719541Z [warning  ] Search prefilter failed, parsing the archive anyway error="Not a gzipped file (b'th')" path=/dev/shm/jtp/full/test_prefilter_treats_an_unrea0/broken.json.gz
PASSED
tests/test_search_engine.py::test_terms_are_anded_and_match_any_field PASSED
tests/test_search_engine.py::test_field_filter_is_exact_not_substring PASSED
tests/test_search_engine.py::test_field_filter_on_a_missing_field_does_not_match PASSED
tests/test_search_engine.py::test_search_collects_only_matching_messages PASSED
tests/test_search_engine.py::test_a_non_matching_archive_is_never_parsed PASSED
tests/test_search_engine.py::test_missing_file_is_reported_not_silently_skipped PASSED
tests/test_search_engine.py::test_paging_returns_every_hit_exactly_once 2026-12-30T03:25:53.761528Z [info     ] Archive search starting        archives=4 filters=0 terms=1
2026-12-30T03:25:53.763490Z [info     ] Archive search finished        cancelled=False examined=31 hits=7 parsed=1 scanned=0 seconds=0.0 truncated=True
2026-12-30T03:25:53.763798Z [info     ] Archive search starting        archives=4 filters=0 terms=1
2026-12-30T03:25:53.766504Z [info     ] Archive search finished        cancelled=False examined=66 hits=7 parsed=2 scanned=1 seconds=0.0 truncated=True
2026-12-30T03:25:53.766808Z [info     ] Archive search starting        archives=4 filters=0 terms=1
2026-12-30T03:25:53.769266Z [info     ] Archive search finished        cancelled=False examined=51 hits=7 parsed=2 scanned=2 seconds=0.0 truncated=True
2026-12-30T03:25:53.769548Z [info     ] Archive search starting        archives=4 filters=0 terms=1
2026-12-30T03:25:53.771076Z [info     ] Archive search finished        cancelled=False examined=36 hits=7 parsed=1 scanned=2 seconds=0.0 truncated=True
2026-12-30T03:25:53.771327Z [info     ] Archive search starting        archives=4 filters=0 terms=1
2026-12-30T03:25:53.774175Z [info     ] Archive search finished        cancelled=False examined=71 hits=7 parsed=2 scanned=3 seconds=0.0 truncated=True
2026-12-30T03:25:53.774480Z [info     ] Archive search starting        archives=4 filters=0 terms=1
2026-12-30T03:25:53.776762Z [info     ] Archive search finished        cancelled=False examined=50 hits=5 parsed=1 scanned=4 seconds=0.0 truncated=False
PASSED
tests/test_search_engine.py::test_an_exhausted_range_reports_no_next_page 2026-12-30T03:25:53.785528Z [info     ] Archive search starting        archives=2 filters=0 terms=1
2026-12-30T03:25:53.788090Z [info     ] Archive search finished        cancelled=False examined=20 hits=4 parsed=2 scanned=2 seconds=0.0 truncated=False
PASSED
tests/test_search_engine.py::test_a_full_page_reports_a_next_page 2026-12-30T03:25:53.798504Z [info     ] Archive search starting        archives=2 filters=0 terms=1
2026-12-30T03:25:53.800240Z [info     ] Archive search finished        cancelled=False examined=21 hits=5 parsed=1 scanned=0 seconds=0.0 truncated=True
PASSED
tests/test_search_engine.py::test_resuming_does_not_rescan_earlier_archives 2026-12-30T03:25:53.814165Z [info     ] Archive search starting        archives=6 filters=0 terms=1
2026-12-30T03:25:53.817638Z [info     ] Archive search finished        cancelled=False examined=56 hits=12 parsed=2 scanned=1 seconds=0.0 truncated=True
2026-12-30T03:25:53.817957Z [info     ] Archive search starting        archives=6 filters=0 terms=1
2026-12-30T03:25:53.821071Z [info     ] Archive search finished        cancelled=False examined=66 hits=12 parsed=2 scanned=2 seconds=0.0 truncated=True
PASSED
tests/test_search_engine.py::test_cancel_stops_and_keeps_a_resume_point 2026-12-30T03:25:53.832263Z [info     ] Archive search starting        archives=5 filters=0 terms=1
2026-12-30T03:25:53.834010Z [info     ] Archive search finished        cancelled=True examined=50 hits=10 parsed=1 scanned=1 seconds=0.0 truncated=False
PASSED
tests/test_search_engine.py::test_field_only_query_needs_no_terms 2026-12-30T03:25:53.841721Z [info     ] Archive search starting        archives=2 filters=1 terms=0
2026-12-30T03:25:53.843844Z [info     ] Archive search finished        cancelled=False examined=40 hits=40 parsed=2 scanned=2 seconds=0.0 truncated=False
PASSED
tests/test_search_engine.py::test_progress_is_reported_per_archive 2026-12-30T03:25:53.852773Z [info     ] Archive search starting        archives=4 filters=0 terms=1
2026-12-30T03:25:53.857616Z [info     ] Archive search finished        cancelled=False examined=80 hits=16 parsed=4 scanned=4 seconds=0.0 truncated=False
PASSED
tests/test_search_engine.py::test_search_yields_between_archives 2026-12-30T03:25:53.865919Z [info     ] Archive search starting        archives=3 filters=0 terms=1
2026-12-30T03:25:53.869507Z [info     ] Archive search finished        cancelled=False examined=30 hits=6 parsed=3 scanned=3 seconds=0.0 truncated=False
PASSED
tests/test_search_engine.py::test_the_total_is_known_before_any_archive_is_opened 2026-12-30T03:25:53.879495Z [info     ] Archive search starting        archives=5 filters=0 terms=1
2026-12-30T03:25:53.885788Z [info     ] Archive search finished        cancelled=False examined=100 hits=20 parsed=5 scanned=5 seconds=0.0 truncated=False
PASSED
tests/test_search_engine.py::test_hits_are_published_while_a_single_archive_is_still_being_parsed PASSED
tests/test_search_engine.py::test_intra_archive_reporting_is_time_throttled PASSED
tests/test_security.py::test_ssrf_blocks_cloud_metadata_and_link_local PASSED
tests/test_security.py::test_ssrf_allows_loopback_and_private PASSED
tests/test_security.py::test_ssrf_handles_bad_input PASSED
tests/test_security.py::test_docs_endpoints_disabled PASSED
tests/test_security_ai.py::test_parse_analysis_validates_and_normalises PASSED
tests/test_security_ai.py::test_unverified_addresses_are_the_ones_the_evidence_never_names PASSED
tests/test_security_ai.py::test_incident_window_is_capped_to_a_day PASSED
tests/test_security_ai.py::test_auto_candidates_new_or_escalated_highest_first_capped PASSED
tests/test_security_ai.py::test_server_ctx_uses_the_detector_connection PASSED
tests/test_security_ai.py::test_evidence_queries_are_fixed_and_scoped PASSED
tests/test_security_ai.py::test_analysis_falls_back_through_response_formats_and_stores_no_messages 2026-12-30T03:25:55.272548Z [info     ] LLM refused a response format; trying the next error='HTTP 400' format=json_schema
PASSED
tests/test_security_ai.py::test_unusable_answer_is_asked_again_then_recorded_as_failed 2026-12-30T03:25:55.360094Z [warning  ] Incident AI analysis failed    error='The model did not return a usable analysis' incident=1
PASSED
tests/test_security_ai.py::test_llm_down_or_budget_used_records_an_error_row 2026-12-30T03:25:55.439247Z [warning  ] Incident AI analysis failed    error='LLM server unreachable (ConnectError)' incident=1
2026-12-30T03:25:55.443608Z [warning  ] Incident AI analysis failed    error='Daily AI token budget used up (500 of 100)' incident=1
PASSED
tests/test_security_ai.py::test_invented_address_is_flagged PASSED
tests/test_security_ai.py::test_analyses_go_with_their_incident PASSED
tests/test_security_ai.py::test_auto_analysis_needs_both_switches_and_stops_on_failure 2026-12-30T03:25:55.661176Z [info     ] Audit                          action=security_ai_analysis detail='incident=1 trigger=auto verdict=benign error=' ip=- user=scheduler
2026-12-30T03:25:55.662835Z [info     ] Audit                          action=security_ai_analysis detail='incident=2 trigger=auto verdict=None error=LLM server unreachable' ip=- user=scheduler
PASSED
tests/test_security_ai.py::test_defaults_are_off PASSED
tests/test_security_ai.py::test_api_gates_runs_and_lists 2026-12-30T03:25:56.209632Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:56.210620Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:25:56.268065Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_api_gates_runs_and_lists0/config.yaml database=/dev/shm/jtp/full/test_api_gates_runs_and_lists0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:25:56.269472Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:25:56.270072Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:25:56.270572Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:25:56.271382Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:25:56.272024Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:25:56.272718Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:25:56.277394Z [info     ] Scheduler started
2026-12-30T03:25:56.277959Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:25:56.378506Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:25:56.385173Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:25:56.505586Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:25:56.603310Z [info     ] Audit                          action=security_ai_analysis detail='incident=1 trigger=manual lang=ja' ip=testclient user=localadmin
2026-12-30T03:25:56.606875Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:25:56.940166Z [warning  ] Graylog index ranges not read  error='[Errno 111] Connection refused' server=s1
2026-12-30T03:25:56.948834Z [info     ] API Audit listener stopped
2026-12-30T03:25:56.953708Z [info     ] Scheduler stopped
PASSED
tests/test_security_ai.py::test_settings_validate_auto_analysis 2026-12-30T03:25:57.545888Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:57.546877Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:25:57.607688Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=True/medium/10 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
PASSED
tests/test_security_ai.py::test_page_escapes_what_the_model_wrote PASSED
tests/test_security_ai.py::test_i18n_keys_for_the_page_exist_in_every_language PASSED
tests/test_security_ai.py::test_verdict_notification_is_opt_in_and_lists_the_matches 2026-12-30T03:25:58.102169Z [info     ] Audit                          action=security_ai_analysis detail='incident=1 trigger=auto verdict=malicious error=' ip=- user=scheduler
2026-12-30T03:25:58.102694Z [info     ] Audit                          action=security_ai_analysis detail='incident=2 trigger=auto verdict=benign error=' ip=- user=scheduler
2026-12-30T03:25:58.103095Z [info     ] Audit                          action=security_ai_analysis detail='incident=3 trigger=auto verdict=suspicious error=' ip=- user=scheduler
2026-12-30T03:25:58.105075Z [info     ] Audit                          action=security_ai_analysis detail='incident=1 trigger=auto verdict=malicious error=' ip=- user=scheduler
2026-12-30T03:25:58.105900Z [info     ] Audit                          action=security_ai_analysis detail='incident=2 trigger=auto verdict=benign error=' ip=- user=scheduler
2026-12-30T03:25:58.106440Z [info     ] Audit                          action=security_ai_analysis detail='incident=3 trigger=auto verdict=suspicious error=' ip=- user=scheduler
PASSED
tests/test_security_ai.py::test_verdict_notification_text PASSED
tests/test_security_ai.py::test_an_answer_cut_off_at_the_limit_is_asked_again_with_more_tokens 2026-12-30T03:25:58.167607Z [info     ] LLM answer cut off at the token limit; asking again with a larger one
PASSED
tests/test_security_ai.py::test_a_chinese_analysis_is_told_to_write_taiwan_usage PASSED
tests/test_security_anomaly.py::test_off_by_default_and_both_fields_are_collected PASSED
tests/test_security_anomaly.py::test_one_failing_field_does_not_stop_the_other PASSED
tests/test_security_anomaly.py::test_usual_rate_counts_quiet_hours_and_skips_days_without_runs PASSED
tests/test_security_anomaly.py::test_a_spike_against_a_learned_history PASSED
tests/test_security_anomaly.py::test_thresholds PASSED
tests/test_security_anomaly.py::test_learning_and_a_new_host PASSED
tests/test_security_anomaly.py::test_history_is_one_row_per_hour_and_pruned PASSED
tests/test_security_anomaly.py::test_runner_records_after_deciding 2026-12-30T03:25:58.678224Z [info     ] Security analysis finished     findings=0 notified=0 queries=0 server=s1 source=scheduled status=ok suppressed=0
PASSED
tests/test_security_anomaly.py::test_not_mapped_to_attack_labels_and_evidence PASSED
tests/test_security_anomaly.py::test_evidence_carries_the_explanation PASSED
tests/test_security_attack.py::test_every_detection_maps_to_known_techniques_and_tactics PASSED
tests/test_security_attack.py::test_urls_follow_mitre_paths PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[ET SCAN NMAP -sS window 1024-want0] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[GPL EXPLOIT ntpdx overflow attempt-want1] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[ET WEB_SERVER Possible SQL Injection Attempt-want2] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[ET MALWARE Cobalt Strike Beacon Observed-want3] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[ET TROJAN Possible Win32 CnC Beacon-want4] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[ET DOS Possible NTP DDoS Inbound-want5] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[ET SCAN Possible SSH brute force-want6] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[ET INFO Observed DNS Query to .cloud TLD-want7] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[ET POLICY curl User-Agent Outbound-want8] PASSED
tests/test_security_attack.py::test_ids_signatures_by_keyword[-want9] PASSED
tests/test_security_attack.py::test_detections_without_a_signature PASSED
tests/test_security_attack.py::test_coverage_states PASSED
tests/test_security_attack.py::test_notification_names_the_techniques PASSED
tests/test_security_attack.py::test_evidence_and_chat_tool_carry_techniques PASSED
tests/test_security_attack.py::test_api_lists_techniques_and_coverage 2026-12-30T03:25:59.552769Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:25:59.553603Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_attack.py::test_page_chips_are_escaped_and_link_only_to_mitre PASSED
tests/test_security_attack.py::test_i18n_keys_exist_in_every_language PASSED
tests/test_security_attack.py::test_every_named_technique_and_tactic_has_a_zh_and_ja_name PASSED
tests/test_security_attack.py::test_mapping_follows_attack_v20 PASSED
tests/test_security_baseline.py::test_all_off_by_default_and_known_everywhere PASSED
tests/test_security_baseline.py::test_unusual_hour_is_reported_once PASSED
tests/test_security_baseline.py::test_an_hour_next_to_the_usual_ones_is_usual PASSED
tests/test_security_baseline.py::test_a_first_weekend_login PASSED
tests/test_security_baseline.py::test_too_little_history_says_nothing PASSED
tests/test_security_baseline.py::test_dormant_needs_a_watched_month PASSED
tests/test_security_baseline.py::test_new_server_for_an_account PASSED
tests/test_security_baseline.py::test_impossible_travel PASSED
tests/test_security_baseline.py::test_travel_that_is_possible_or_usual PASSED
tests/test_security_baseline.py::test_new_external_network_of_an_important_server PASSED
tests/test_security_baseline.py::test_important_addresses PASSED
tests/test_security_baseline.py::test_the_engine_asks_once_for_two_detections_and_says_why_one_cannot_run PASSED
tests/test_security_baseline.py::test_history_is_pruned PASSED
tests/test_security_baseline.py::test_hours_text_and_midnight PASSED
tests/test_security_blindspots.py::test_every_probe_is_tied_to_a_query PASSED
tests/test_security_blindspots.py::test_what_each_source_gets PASSED
tests/test_security_blindspots.py::test_no_category_anywhere_is_not_unparsed PASSED
tests/test_security_blindspots.py::test_assets_without_logs PASSED
tests/test_security_blindspots.py::test_rules_that_need_a_look PASSED
tests/test_security_blindspots.py::test_one_failing_query_does_not_stop_the_rest PASSED
tests/test_security_blindspots.py::test_group_fetch_shapes PASSED
tests/test_security_blindspots.py::test_the_check_runs_once_and_its_result_stays 2026-12-30T03:26:01.683092Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_the_check_runs_once_and_i0/config.yaml database=/dev/shm/jtp/full/test_the_check_runs_once_and_i0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:26:01.685468Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:26:01.686678Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:26:01.687317Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:26:01.688024Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:26:01.688997Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:26:01.689585Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:26:01.693231Z [info     ] Scheduler started
2026-12-30T03:26:01.693940Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:26:01.694193Z [info     ] API Audit disabled
2026-12-30T03:26:01.699325Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:26:01.946411Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:01.947374Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:02.062626Z [info     ] Audit                          action=security_blind_check detail='server=log9' ip=testclient user=localadmin
2026-12-30T03:26:02.878319Z [info     ] Audit                          action=security_blind_check detail='server=log9' ip=testclient user=localadmin
2026-12-30T03:26:03.605233Z [warning  ] Blind spot check failed        error='cats: HTTP 500' server=log9
2026-12-30T03:26:03.673431Z [info     ] Audit                          action=security_blind_check detail='server=log9' ip=testclient user=localadmin
2026-12-30T03:26:03.794436Z [warning  ] Blind spot check failed        error='Blind spot check stopped: Graylog heap at 99%' server=log9
PASSED2026-12-30T03:26:03.872013Z [info     ] API Audit listener stopped
2026-12-30T03:26:03.875199Z [info     ] Scheduler stopped

tests/test_security_block.py::test_off_until_someone_turns_it_on PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[10.0.0.1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[192.168.1.0/24] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[127.0.0.1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[0.0.0.0] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[100.64.3.4] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[169.254.1.1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[224.0.0.5] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[255.255.255.255] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[192.0.2.1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[::1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[fe80::1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[fd00::5] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[2001:db8::1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[::ffff:10.0.0.1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[8.8.8.8] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[168.95.1.1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[8.8.8.0/24] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[2001:4860:4860::8888] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[2002:0808:0808::1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[64:ff9b::808:808] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[45.33.0.0/16] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[0.0.0.0/0] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[2600::/32] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[::/0] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[None] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[evil.example] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[45.33.32.156 or 1] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[45.33.32.156\n0.0.0.0/0] PASSED
tests/test_security_block.py::test_what_must_not_be_blocked_is_refused[12345678901234567890123456789012345678901] PASSED
tests/test_security_block.py::test_protected_addresses_are_refused_and_say_why PASSED
tests/test_security_block.py::test_thousands_of_own_addresses_are_guarded_without_slowing_the_list PASSED
tests/test_security_block.py::test_the_list_always_holds_the_placeholder PASSED
tests/test_security_block.py::test_a_person_blocks_and_the_firewall_reads_it 2026-12-30T03:26:07.860344Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:07.861580Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:08.231092Z [info     ] Audit                          action=security_block_added detail='address=45.33.32.156 hours=24 block=1 reason=scan' ip=testclient user=localadmin
2026-12-30T03:26:08.338825Z [info     ] Audit                          action=security_block_url detail='a new address for the block list; the old one stopped working' ip=testclient user=localadmin
2026-12-30T03:26:08.571591Z [info     ] Audit                          action=security_block_released detail='address=45.33.32.156 block=1 reason=' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_an_entry_ends_by_itself_and_its_end_can_move 2026-12-30T03:26:09.531276Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:09.532558Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:09.579025Z [info     ] Audit                          action=security_block_added detail='address=45.33.32.156 hours=1 block=1 reason=scan' ip=testclient user=localadmin
2026-12-30T03:26:09.605078Z [info     ] Audit                          action=security_block_end_changed detail='address=45.33.32.156 hours=72 block=1' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_an_address_protected_later_leaves_the_list 2026-12-30T03:26:11.026001Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:11.031425Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:11.097698Z [info     ] Audit                          action=security_block_added detail='address=45.33.32.156 hours=24 block=1 reason=scan' ip=testclient user=localadmin
2026-12-30T03:26:11.125541Z [info     ] Audit                          action=security_block_url detail='a new address for the block list; the old one stopped working' ip=testclient user=localadmin
2026-12-30T03:26:11.152029Z [info     ] Audit                          action=security_block_settings detail='enabled=True ai_propose=False hours=24 protected=1 readers=' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_switched_off_gives_the_placeholder_only 2026-12-30T03:26:11.846021Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:11.847055Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:11.913971Z [info     ] Audit                          action=security_block_added detail='address=45.33.32.156 hours=24 block=1 reason=scan' ip=testclient user=localadmin
2026-12-30T03:26:11.933843Z [info     ] Audit                          action=security_block_url detail='a new address for the block list; the old one stopped working' ip=testclient user=localadmin
2026-12-30T03:26:11.969889Z [info     ] Audit                          action=security_block_settings detail='enabled=False ai_propose=False hours=24 protected=0 readers=' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_an_error_is_never_a_short_list 2026-12-30T03:26:12.644114Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:12.645036Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:12.698489Z [info     ] Audit                          action=security_block_added detail='address=45.33.32.156 hours=24 block=1 reason=scan' ip=testclient user=localadmin
2026-12-30T03:26:12.726806Z [info     ] Audit                          action=security_block_url detail='a new address for the block list; the old one stopped working' ip=testclient user=localadmin
2026-12-30T03:26:12.751233Z [error    ] Block list could not be read   error='database is locked'
PASSED
tests/test_security_block.py::test_the_address_of_the_list_is_a_credential 2026-12-30T03:26:13.601819Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:13.603064Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:13.660477Z [info     ] Audit                          action=security_block_url detail='a new address for the block list; the old one stopped working' ip=testclient user=localadmin
2026-12-30T03:26:13.742929Z [warning  ] Block list refused             ip=testclient reason='unknown address of the list'
2026-12-30T03:26:13.992834Z [info     ] Audit                          action=security_block_url detail='a new address for the block list; the old one stopped working' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_no_address_yet_means_no_list 2026-12-30T03:26:14.833154Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:14.833896Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:14.895316Z [warning  ] Block list refused             ip=testclient reason='unknown address of the list'
PASSED
tests/test_security_block.py::test_only_the_named_firewalls_read_it PASSED
tests/test_security_block.py::test_signed_in_people_only 2026-12-30T03:26:15.607418Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:15.608717Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_the_general_settings_form_cannot_change_it 2026-12-30T03:26:17.107019Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:17.107849Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:17.151158Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_settings_are_checked_and_kept 2026-12-30T03:26:17.809334Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:17.810798Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:17.929207Z [info     ] Audit                          action=security_block_settings detail='enabled=True ai_propose=False hours=72 protected=1 readers=45.33.33.1' ip=testclient user=localadmin
2026-12-30T03:26:17.980106Z [info     ] Audit                          action=security_block_url detail='a new address for the block list; the old one stopped working' ip=testclient user=localadmin
2026-12-30T03:26:18.013615Z [info     ] Audit                          action=security_block_settings detail='enabled=True ai_propose=False hours=24 protected=1 readers=45.33.33.1' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_only_a_sure_malicious_verdict_proposes 2026-12-30T03:26:18.094019Z [info     ] Audit                          action=security_block_proposed detail='address=45.33.32.156 incident=1 block=1' ip=- user='AI analysis'
PASSED
tests/test_security_block.py::test_an_address_the_model_wrote_is_never_proposed PASSED
tests/test_security_block.py::test_a_person_approves_or_turns_down 2026-12-30T03:26:18.841367Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:18.842563Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:18.897271Z [info     ] Audit                          action=security_block_proposed detail='address=45.33.32.156 incident=1 block=1' ip=- user='AI analysis'
2026-12-30T03:26:18.900686Z [info     ] Audit                          action=security_block_proposed detail='address=45.33.32.200 incident=2 block=2' ip=- user='AI analysis'
2026-12-30T03:26:18.947727Z [info     ] Audit                          action=security_block_approved detail='address=45.33.32.156 hours=24 block=1 incident=1' ip=testclient user=localadmin
2026-12-30T03:26:18.987872Z [info     ] Audit                          action=security_block_rejected detail='address=45.33.32.200 block=2 reason=' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_an_old_proposal_cannot_be_approved 2026-12-30T03:26:19.664999Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:19.666004Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_blocking_directly_answers_the_open_proposal 2026-12-30T03:26:20.692819Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:20.694040Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:20.777649Z [info     ] Audit                          action=security_block_added detail='address=45.33.32.156 hours=24 block=2 reason=scan' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_the_list_has_a_limit 2026-12-30T03:26:22.212868Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:22.214292Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:22.267376Z [info     ] Audit                          action=security_block_added detail='address=45.33.32.1 hours=24 block=1 reason=scan' ip=testclient user=localadmin
2026-12-30T03:26:22.287138Z [info     ] Audit                          action=security_block_added detail='address=45.33.32.2 hours=24 block=2 reason=scan' ip=testclient user=localadmin
PASSED
tests/test_security_block.py::test_a_failure_while_proposing_does_not_lose_the_analysis PASSED
tests/test_security_cases.py::test_case_lifecycle_and_timeline PASSED
tests/test_security_cases.py::test_update_ignores_fields_outside_the_whitelist PASSED
tests/test_security_cases.py::test_retention_keeps_incidents_that_are_case_evidence PASSED
tests/test_security_cases.py::test_chat_tools_read_cases 2026-12-30T03:26:22.692108Z [info     ] AI tool failed                 channel=chat error='status: open, in_progress or closed' tool=list_security_cases
PASSED
tests/test_security_cases.py::test_api_flow_validation_and_audit 2026-12-30T03:26:23.525384Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:23.529261Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:23.916263Z [info     ] Audit                          action=security_case_created detail='case=1 incidents=[1] title=Spray' ip=testclient user=localadmin
2026-12-30T03:26:24.165103Z [info     ] Audit                          action=security_case_updated detail='case=1 status=in_progress assignee=bob' ip=testclient user=localadmin
2026-12-30T03:26:24.224781Z [info     ] Audit                          action=security_case_note detail='case=1 note=5' ip=testclient user=localadmin
2026-12-30T03:26:24.364088Z [info     ] Audit                          action=security_case_incidents detail='case=1 removed=[1]' ip=testclient user=localadmin
2026-12-30T03:26:24.598732Z [info     ] Audit                          action=security_case_incidents detail='case=1 added=[1]' ip=testclient user=localadmin
PASSED
tests/test_security_cases.py::test_case_dialog_escapes_everything PASSED
tests/test_security_cases.py::test_markdown_report PASSED
tests/test_security_cases.py::test_i18n_keys_exist_in_every_language PASSED
tests/test_security_context.py::test_waf_scan_gets_reporter_site_paths_and_responses_from_its_own_query PASSED
tests/test_security_context.py::test_site_field_names_and_the_entity_field_itself_is_skipped PASSED
tests/test_security_context.py::test_a_failed_field_is_left_out_and_the_others_kept PASSED
tests/test_security_context.py::test_cost_is_capped_highest_first PASSED
tests/test_security_context.py::test_what_is_about_to_be_notified_comes_before_ongoing_ones PASSED
tests/test_security_context.py::test_the_stored_names_survive_a_run_that_did_not_ask PASSED
tests/test_security_digest.py::test_build_digest PASSED
tests/test_security_digest.py::test_health PASSED
tests/test_security_digest.py::test_text PASSED
tests/test_security_digest.py::test_api 2026-12-30T03:26:27.668232Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:27.669554Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:27.934002Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=True/30 7 * * 5 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
2026-12-30T03:26:28.164152Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=True/30 7 * * 5 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
2026-12-30T03:26:28.464091Z [info     ] Audit                          action=security_digest_sent detail='new=0 runs=0' ip=testclient user=localadmin
PASSED
tests/test_security_digest.py::test_schedule 2026-12-30T03:26:28.679141Z [warning  ] Invalid security digest cron, using Monday 08:00 cron=bad error='use five fields: minute hour day month weekday'
PASSED
tests/test_security_digest.py::test_zh_text_uses_full_width_punctuation PASSED
tests/test_security_digest.py::test_labels PASSED
tests/test_security_digest.py::test_the_summary_cron_is_one_fixed_time_that_runs PASSED
tests/test_security_digest.py::test_a_bad_stored_summary_cron_does_not_stop_the_analysis_job 2026-12-30T03:26:29.609941Z [warning  ] Invalid security digest cron, using Monday 08:00 cron='0 8 * * 8' error='not a valid cron (KeyError)'
PASSED
tests/test_security_entity.py::test_a_score_fades_with_age_and_history_counts_little PASSED
tests/test_security_entity.py::test_a_day_without_a_record_is_a_gap_not_a_zero PASSED
tests/test_security_entity.py::test_recording_twice_a_day_keeps_the_last PASSED
tests/test_security_entity.py::test_large_id_lists_are_read_whole PASSED
tests/test_security_entity.py::test_entity_view PASSED
tests/test_security_entity.py::test_only_closed_history_is_said_apart PASSED
tests/test_security_entity.py::test_build_briefing PASSED
tests/test_security_entity.py::test_no_comparison_without_history PASSED
tests/test_security_entity.py::test_briefing_text PASSED
tests/test_security_entity.py::test_quiet_day_and_broken_day_read_differently PASSED
tests/test_security_entity.py::test_api_and_schedule 2026-12-30T03:26:31.517427Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:31.518865Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:31.831489Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=True/30 7 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
2026-12-30T03:26:31.849663Z [info     ] Audit                          action=security_briefing_sent detail='new=1 waiting=1' ip=testclient user=localadmin
2026-12-30T03:26:31.858938Z [warning  ] Invalid security briefing cron, using 08:00 every day cron='99 99 * * *' error='not a valid cron (ValueError)'
PASSED
tests/test_security_entity.py::test_ids_signatures_are_not_ranked_but_counted PASSED
tests/test_security_entity.py::test_a_recurring_incident_is_one_line_of_the_briefing PASSED
tests/test_security_export.py::test_filters_by_text_detection_and_time 2026-12-30T03:26:32.885794Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:32.886878Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_export.py::test_every_export_format 2026-12-30T03:26:34.146772Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:34.153068Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:34.252436Z [info     ] Audit                          action=security_incidents_exported detail='rows=3 format=csv status=* severity=*' ip=testclient user=localadmin
2026-12-30T03:26:34.277544Z [info     ] Audit                          action=security_incidents_exported detail='rows=2 format=xlsx status=* severity=* days=7' ip=testclient user=localadmin
2026-12-30T03:26:34.315753Z [info     ] Audit                          action=security_incidents_exported detail='rows=3 format=ods status=* severity=*' ip=testclient user=localadmin
2026-12-30T03:26:34.378730Z [info     ] Audit                          action=security_incidents_exported detail='rows=1 format=json status=* severity=* q=203.0' ip=testclient user=localadmin
2026-12-30T03:26:34.408089Z [info     ] Audit                          action=security_incidents_exported detail='rows=3 format=md status=* severity=*' ip=testclient user=localadmin
2026-12-30T03:26:34.483974Z [info     ] Audit                          action=security_incidents_exported detail='rows=3 format=csv status=* severity=*' ip=testclient user=localadmin
PASSED
tests/test_security_fieldmap.py::test_defaults_are_exactly_the_old_probes PASSED
tests/test_security_fieldmap.py::test_validate PASSED
tests/test_security_fieldmap.py::test_a_broken_stored_map_falls_back_key_by_key PASSED
tests/test_security_fieldmap.py::test_the_engine_reads_the_mapped_fields_and_keeps_gim_metric_names PASSED
tests/test_security_fieldmap.py::test_mapped_queries_and_the_other_probes PASSED
tests/test_security_fieldmap.py::test_success_after_fail_uses_the_mapped_success_query PASSED
tests/test_security_fieldmap.py::test_new_source_findings_query_uses_the_map PASSED
tests/test_security_fieldmap.py::test_detector_rows_show_the_mapped_query_fields_and_exclusion PASSED
tests/test_security_fieldmap.py::test_ai_evidence_breaks_down_by_the_mapped_fields PASSED
tests/test_security_fieldmap.py::test_candidates_pick_by_value_shape_and_name PASSED
tests/test_security_fieldmap.py::test_detect_on_a_log4_shaped_site PASSED
tests/test_security_fieldmap.py::test_detect_stops_at_a_query_that_matches_nothing PASSED
tests/test_security_fieldmap.py::test_text_severity_is_read_when_opensearch_refuses_a_minimum PASSED
tests/test_security_fieldmap.py::test_another_refusal_is_still_an_error PASSED
tests/test_security_fieldmap.py::test_graylog_dash_is_no_value PASSED
tests/test_security_fieldmap.py::test_a_text_severity_field_is_offered PASSED
tests/test_security_fieldmap.py::test_presets_are_usable_as_they_are PASSED
tests/test_security_fieldmap.py::test_api_save_and_detect 2026-12-30T03:26:36.239256Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:36.240180Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:36.305553Z [info     ] Audit                          action=security_fieldmap_saved detail='f_account=user f_peer=sourceip,source_ip' ip=testclient user=localadmin
2026-12-30T03:26:36.360835Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
2026-12-30T03:26:36.497789Z [info     ] Audit                          action=security_fieldmap_saved detail=defaults ip=testclient user=localadmin
PASSED
tests/test_security_hunt.py::test_off_until_someone_turns_it_on PASSED
tests/test_security_hunt.py::test_new_is_what_the_days_before_do_not_have PASSED
tests/test_security_hunt.py::test_with_no_history_nothing_is_called_new PASSED
tests/test_security_hunt.py::test_known_names_and_long_lists_are_counted_not_hidden PASSED
tests/test_security_hunt.py::test_one_failing_look_does_not_end_the_others PASSED
tests/test_security_hunt.py::test_a_hunt_from_leads_to_findings PASSED
tests/test_security_hunt.py::test_seen_with_takes_only_the_leads_of_its_looks PASSED
tests/test_security_hunt.py::test_what_the_evidence_does_not_hold_is_marked PASSED
tests/test_security_hunt.py::test_a_quiet_day_asks_no_model PASSED
tests/test_security_hunt.py::test_a_failure_is_stored_as_one 2026-12-30T03:26:36.977312Z [warning  ] Threat hunt failed             error='Graylog HTTP 500'
2026-12-30T03:26:36.987029Z [warning  ] Threat hunt failed             error='The model did not return a usable report'
PASSED
tests/test_security_hunt.py::test_answers_reach_the_next_hunts PASSED
tests/test_security_hunt.py::test_one_at_a_time PASSED
tests/test_security_hunt.py::test_only_the_newest_hunts_are_kept PASSED
tests/test_security_hunt.py::test_the_routes 2026-12-30T03:26:37.942179Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:37.943152Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:38.055821Z [info     ] Audit                          action=security_hunt_stopped detail= ip=testclient user=localadmin
2026-12-30T03:26:38.228970Z [info     ] Audit                          action=security_hunt_answer detail='hunt=1 finding=1 answer=useful' ip=testclient user=localadmin
2026-12-30T03:26:38.275201Z [info     ] Audit                          action=security_hunt_answer detail='hunt=1 finding=1 answer=cleared' ip=testclient user=localadmin
PASSED
tests/test_security_hunt.py::test_the_briefing_names_what_to_check PASSED
tests/test_security_hunt.py::test_schedule_and_settings 2026-12-30T03:26:38.537474Z [warning  ] Invalid threat hunt cron, using 06:30 every day cron=bad error='use five fields: minute hour day month weekday'
2026-12-30T03:26:39.322609Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:39.323371Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:39.560220Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=True/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
PASSED
tests/test_security_hunt.py::test_dns_names_reads_the_most_queried_and_skips_what_says_nothing PASSED
tests/test_security_hunt.py::test_who_changes_settings_or_sends_mail_for_the_first_time PASSED
tests/test_security_hunt.py::test_every_look_has_its_words_and_can_be_followed_up PASSED
tests/test_security_incidents.py::test_bruteforce_threshold_and_external_severity PASSED
tests/test_security_incidents.py::test_spray_and_multi_host_use_cardinality PASSED
tests/test_security_incidents.py::test_empty_value_bucket_is_coverage_not_an_incident PASSED
tests/test_security_incidents.py::test_a_scan_the_waf_blocked_is_recorded_low_unless_it_is_a_flood PASSED
tests/test_security_incidents.py::test_blocked_count_failure_keeps_the_incident_as_before PASSED
tests/test_security_incidents.py::test_blocked_query_comes_from_the_field_map PASSED
tests/test_security_incidents.py::test_a_visit_that_is_mostly_scripts_and_pictures_is_no_scan PASSED
tests/test_security_incidents.py::test_many_pages_the_waf_calls_ordinary_are_recorded_low PASSED
tests/test_security_incidents.py::test_an_attack_among_ordinary_requests_keeps_its_severity PASSED
tests/test_security_incidents.py::test_all_that_was_no_ordinary_request_was_refused PASSED
tests/test_security_incidents.py::test_a_failed_query_leaves_the_detection_as_it_was PASSED
tests/test_security_incidents.py::test_a_scanner_behind_a_hundred_visitors_is_seen PASSED
tests/test_security_incidents.py::test_the_mark_of_an_ordinary_request_comes_from_the_field_map PASSED
tests/test_security_incidents.py::test_static_file_expression PASSED
tests/test_security_incidents.py::test_every_peer_field_is_tried_so_the_waf_client_ip_is_seen PASSED
tests/test_security_incidents.py::test_detectors_sharing_a_probe_share_one_search PASSED
tests/test_security_incidents.py::test_ids_severity_rules PASSED
tests/test_security_incidents.py::test_success_after_failures_needs_the_second_search PASSED
tests/test_security_incidents.py::test_a_failing_search_is_recorded_and_the_rest_still_run PASSED
tests/test_security_incidents.py::test_exclusions_and_settings PASSED
tests/test_security_incidents.py::test_entity_text_is_quoted_in_the_graylog_query PASSED
tests/test_security_incidents.py::test_is_external PASSED
tests/test_security_incidents.py::test_every_detector_has_a_known_probe_and_severity_rules PASSED
tests/test_security_incidents.py::test_aggregate_body_and_rows PASSED
tests/test_security_incidents.py::test_incident_lifecycle PASSED
tests/test_security_incidents.py::test_learning_period_suppresses_new PASSED
tests/test_security_incidents.py::test_list_filters_and_prune PASSED
tests/test_security_incidents.py::test_notify_decision[change0-None-high-high-True] PASSED
tests/test_security_incidents.py::test_notify_decision[change1-None-medium-high-False] PASSED
tests/test_security_incidents.py::test_notify_decision[change2-2026-11-19T09:55:00Z-high-medium-True] PASSED
tests/test_security_incidents.py::test_notify_decision[change3-2026-11-19T09:55:00Z-high-high-False] PASSED
tests/test_security_incidents.py::test_notify_decision[change4-2026-11-18T09:00:00Z-high-high-True] PASSED
tests/test_security_incidents.py::test_notify_decision[change5-None-high-high-True] PASSED
tests/test_security_incidents.py::test_notify_decision[change6-None-high-off-False] PASSED
tests/test_security_incidents.py::test_notification_text_is_neutralised PASSED
tests/test_security_incidents.py::test_email_and_slack_bodies_escape_log_text PASSED
tests/test_security_incidents.py::test_off_by_default_and_settings_register_the_job 2026-12-30T03:26:41.112571Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:41.113432Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:41.176041Z [info     ] Audit                          action=security_settings_saved detail='enabled=True server=(default) interval=5m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
2026-12-30T03:26:41.206870Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=5m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
PASSED
tests/test_security_incidents.py::test_settings_validation 2026-12-30T03:26:41.965121Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:41.965996Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_incidents.py::test_incident_api 2026-12-30T03:26:43.066669Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:43.068213Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:43.313651Z [warning  ] Graylog index ranges not read  error='[Errno 111] Connection refused' server=a
2026-12-30T03:26:43.486280Z [info     ] Audit                          action=security_incident_status detail='incident=1 status=acknowledged' ip=testclient user=localadmin
PASSED
tests/test_security_incidents.py::test_unreachable_graylog_is_a_failed_run_and_alerts_once 2026-12-30T03:26:45.272481Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:45.273260Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:45.645733Z [warning  ] Security analysis failed       error='Graylog health could not be read' server=a
2026-12-30T03:26:45.765972Z [warning  ] Security analysis failed       error='Graylog health could not be read' server=a
2026-12-30T03:26:45.870064Z [warning  ] Security analysis failed       error='Graylog health could not be read' server=a
2026-12-30T03:26:45.995769Z [warning  ] Security analysis failed       error='Graylog health could not be read' server=a
2026-12-30T03:26:46.122390Z [warning  ] Security analysis failed       error='Graylog health could not be read' server=a
PASSED
tests/test_security_incidents.py::test_two_runs_notify_once_then_hold 2026-12-30T03:26:46.953253Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:46.954580Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:47.245200Z [info     ] Security analysis finished     findings=1 notified=1 queries=9 server=a source=scheduled status=ok suppressed=0
2026-12-30T03:26:47.451815Z [info     ] Security analysis finished     findings=1 notified=0 queries=9 server=a source=scheduled status=ok suppressed=0
PASSED
tests/test_security_incidents.py::test_runner_stores_the_context_and_notifies_with_it 2026-12-30T03:26:48.163038Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:48.163974Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:48.390033Z [info     ] Security analysis finished     findings=1 notified=1 queries=9 server=a source=scheduled status=ok suppressed=0
PASSED
tests/test_security_incidents.py::test_a_restart_does_not_put_the_analysis_off 2026-12-30T03:26:49.130610Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:49.132089Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_incidents.py::test_the_analysis_is_registered_even_when_its_last_run_cannot_be_read 2026-12-30T03:26:49.840511Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:49.841289Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:49.873053Z [warning  ] The time of the last security analysis could not be read error='division by zero'
PASSED
tests/test_security_inside.py::test_host_program_and_name_of_the_target_are_found PASSED
tests/test_security_inside.py::test_the_alert_port_is_used_first_and_another_port_is_named_as_such PASSED
tests/test_security_inside.py::test_without_a_port_in_the_alert_there_is_one_pass PASSED
tests/test_security_inside.py::test_several_targets_are_told_apart PASSED
tests/test_security_inside.py::test_other_findings_cost_nothing[f0] PASSED
tests/test_security_inside.py::test_other_findings_cost_nothing[f1] PASSED
tests/test_security_inside.py::test_other_findings_cost_nothing[f2] PASSED
tests/test_security_inside.py::test_other_findings_cost_nothing[f3] PASSED
tests/test_security_inside.py::test_a_site_without_own_addresses_costs_nothing PASSED
tests/test_security_inside.py::test_an_internal_target_is_not_looked_up PASSED
tests/test_security_inside.py::test_a_failed_query_is_noted_and_not_repeated PASSED
tests/test_security_inside.py::test_cost_is_capped_and_new_ones_come_first PASSED
tests/test_security_inside.py::test_fields_this_graylog_does_not_have_are_not_queried 2026-12-30T03:26:49.981617Z [info     ] Field list not read            error='HTTP 500'
PASSED
tests/test_security_inside.py::test_a_later_run_that_finds_nothing_keeps_it_for_the_same_target PASSED
tests/test_security_inside.py::test_every_text_exists_and_the_notification_shows_it[en] PASSED
tests/test_security_inside.py::test_every_text_exists_and_the_notification_shows_it[zh-TW] PASSED
tests/test_security_inside.py::test_every_text_exists_and_the_notification_shows_it[ja] PASSED
tests/test_security_inside.py::test_what_other_records_say_is_not_offered_as_a_condition PASSED
tests/test_security_investigate.py::test_it_is_off_until_someone_turns_it_on PASSED
tests/test_security_investigate.py::test_rounds_steps_and_what_is_kept PASSED
tests/test_security_investigate.py::test_only_menu_entries_about_known_values PASSED
tests/test_security_investigate.py::test_a_value_in_a_message_does_not_become_known PASSED
tests/test_security_investigate.py::test_every_menu_entry_has_its_code_and_its_texts PASSED
tests/test_security_investigate.py::test_each_entry_answers[logins_from_address-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[logins_of_account-root] PASSED
tests/test_security_investigate.py::test_each_entry_answers[web_requests-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[ids_alerts-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[connections_from-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[other_activity-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[activity_after-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[usual_activity-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[read_messages-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[related_incidents-45.33.32.156] PASSED
tests/test_security_investigate.py::test_each_entry_answers[threat_intel-45.33.32.156] PASSED
tests/test_security_investigate.py::test_a_value_cannot_leave_its_quotes PASSED
tests/test_security_investigate.py::test_limits_end_it_and_a_verdict_still_comes[<lambda>-rounds] PASSED
tests/test_security_investigate.py::test_limits_end_it_and_a_verdict_still_comes[<lambda>-searches] PASSED
tests/test_security_investigate.py::test_limits_end_it_and_a_verdict_still_comes[<lambda>-tokens] PASSED
tests/test_security_investigate.py::test_the_search_limit_is_hard PASSED
tests/test_security_investigate.py::test_a_passed_deadline_starts_no_round PASSED
tests/test_security_investigate.py::test_stop_and_the_switch_end_a_running_one[stop] PASSED
tests/test_security_investigate.py::test_stop_and_the_switch_end_a_running_one[switch] PASSED
tests/test_security_investigate.py::test_a_model_that_fails_to_plan_still_judges PASSED
tests/test_security_investigate.py::test_a_failed_step_is_named_as_missing_evidence PASSED
tests/test_security_investigate.py::test_the_kind_belongs_to_a_benign_verdict_only PASSED
tests/test_security_investigate.py::test_feedback_numbers_filter_and_export 2026-12-30T03:26:53.275034Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:53.275988Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:53.325500Z [info     ] Audit                          action=security_ai_feedback detail='analysis=1 feedback=right' ip=testclient user=localadmin
2026-12-30T03:26:53.344745Z [info     ] Audit                          action=security_ai_feedback detail='analysis=2 feedback=wrong verdict=benign' ip=testclient user=localadmin
2026-12-30T03:26:53.460112Z [info     ] Audit                          action=security_ai_feedback detail='analysis=2 feedback=cleared' ip=testclient user=localadmin
2026-12-30T03:26:53.596064Z [info     ] Audit                          action=security_incidents_exported detail='rows=1 format=csv status=* severity=* ai=suspicious' ip=testclient user=localadmin
PASSED
tests/test_security_investigate.py::test_notes_reach_the_model_only_when_they_concern_the_incident PASSED
tests/test_security_investigate.py::test_an_ai_note_waits_and_ends 2026-12-30T03:26:55.371627Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:55.373912Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:55.484456Z [info     ] Audit                          action=security_knowledge_approved detail='note=1 subject=45.33.32.156' ip=testclient user=localadmin
2026-12-30T03:26:55.502321Z [info     ] Audit                          action=security_knowledge_deleted detail='note=1 subject=45.33.32.156' ip=testclient user=localadmin
PASSED
tests/test_security_investigate.py::test_note_fields_are_checked 2026-12-30T03:26:56.262425Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:56.263329Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:26:56.525831Z [info     ] Audit                          action=security_knowledge_added detail='note=1 subject=10.0.0.0/16' ip=testclient user=localadmin
PASSED
tests/test_security_investigate.py::test_a_database_of_1_50_gets_the_columns PASSED
tests/test_security_investigate.py::test_the_page_escapes_steps_and_notes PASSED
tests/test_security_logins.py::test_a_password_that_was_guessed PASSED
tests/test_security_logins.py::test_failures_after_the_first_success_do_not_count_as_a_run PASSED
tests/test_security_logins.py::test_the_account_used_this_address_before PASSED
tests/test_security_logins.py::test_an_old_password_next_to_ordinary_use PASSED
tests/test_security_logins.py::test_many_accounts_and_one_gets_in PASSED
tests/test_security_logins.py::test_every_success_came_first PASSED
tests/test_security_logins.py::test_an_outside_address_stays_high[events0] PASSED
tests/test_security_logins.py::test_an_outside_address_stays_high[events1] PASSED
tests/test_security_logins.py::test_an_outside_address_stays_high[events2] PASSED
tests/test_security_logins.py::test_names_are_compared_without_domain_and_case PASSED
tests/test_security_logins.py::test_what_cannot_be_read_stays_as_it_was PASSED
tests/test_security_logins.py::test_a_long_account_list_is_not_read_as_complete PASSED
tests/test_security_logins.py::test_the_cost_is_bounded PASSED
tests/test_security_logins.py::test_one_login_recorded_as_failed_and_accepted PASSED
tests/test_security_logins.py::test_pairs_do_not_hide_anything_else PASSED
tests/test_security_logins.py::test_a_level_from_the_old_rule_is_corrected_once_and_not_sent_again[None] PASSED
tests/test_security_logins.py::test_a_level_from_the_old_rule_is_corrected_once_and_not_sent_again[] PASSED
tests/test_security_logins.py::test_a_level_from_the_old_rule_is_corrected_once_and_not_sent_again[mixed] PASSED
tests/test_security_logins.py::test_a_level_from_the_old_rule_is_corrected_once_and_not_sent_again[paired] PASSED
tests/test_security_logins.py::test_a_level_from_the_old_rule_is_corrected_once_and_not_sent_again[other] PASSED
tests/test_security_logins.py::test_a_judged_guess_keeps_its_level[guessed] PASSED
tests/test_security_logins.py::test_a_judged_guess_keeps_its_level[usual] PASSED
tests/test_security_logins.py::test_a_judged_guess_keeps_its_level[spray] PASSED
tests/test_security_logins.py::test_a_new_incident_and_an_unread_run_keep_the_level PASSED
tests/test_security_logins.py::test_a_quiet_case_is_not_evidence_of_a_technique PASSED
tests/test_security_logins.py::test_the_message_says_what_happened PASSED
tests/test_security_logins.py::test_the_message_for_an_outside_address_and_other_accounts PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[guessed-en] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[guessed-zh-TW] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[guessed-ja] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[usual-en] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[usual-zh-TW] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[usual-ja] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[spray-en] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[spray-zh-TW] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[spray-ja] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[mixed-en] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[mixed-zh-TW] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[mixed-ja] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[paired-en] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[paired-zh-TW] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[paired-ja] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[other-en] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[other-zh-TW] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[other-ja] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[-en] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[-zh-TW] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[-ja] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[None-en] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[None-zh-TW] PASSED
tests/test_security_logins.py::test_every_kind_has_a_sentence_in_every_language[None-ja] PASSED
tests/test_security_logins.py::test_the_page_and_the_message_use_the_same_words PASSED
tests/test_security_logins.py::test_page_note_is_escaped_and_complete PASSED
tests/test_security_logins.py::test_the_page_names_an_account_once_when_it_is_the_same PASSED
tests/test_security_new_source.py::test_off_by_default_and_pairs_are_collected PASSED
tests/test_security_new_source.py::test_learning_memory_and_one_finding_per_account PASSED
tests/test_security_new_source.py::test_prune_forgets_old_pairs PASSED
tests/test_security_new_source.py::test_attack_and_labels PASSED
tests/test_security_overview.py::test_summary 2026-12-30T03:26:59.832718Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:26:59.833677Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_overview.py::test_chart_is_plain_svg_without_inline_style PASSED
tests/test_security_overview.py::test_i18n_keys_exist_in_every_language PASSED
tests/test_security_overview.py::test_attack_watched_uses_a_day_of_runs_not_the_last_quiet_one 2026-12-30T03:27:00.702620Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:00.703523Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_overview.py::test_incidents_csv_export 2026-12-30T03:27:01.683265Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:01.691038Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:01.778705Z [info     ] Audit                          action=security_incidents_exported detail='rows=2 format=csv status=* severity=*' ip=testclient user=localadmin
2026-12-30T03:27:01.813935Z [info     ] Audit                          action=security_incidents_exported detail='rows=1 format=csv status=* severity=high' ip=testclient user=localadmin
PASSED
tests/test_security_review_fixes.py::test_an_empty_retention_box_cannot_delete_every_incident 2026-12-30T03:27:02.960702Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:02.961917Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:03.205992Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
2026-12-30T03:27:04.008769Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
2026-12-30T03:27:04.045358Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
2026-12-30T03:27:04.092980Z [info     ] Audit                          action=security_settings_saved detail='enabled=False server=(default) interval=15m window=60m ai_auto=False/high/3 ai_investigate=False/3 digest=False/0 8 * * 1 briefing=False/0 8 * * * hunt=False/30 6 * * * own_addresses=0 service_accounts=0 vulnerabilities=False' ip=testclient user=localadmin
PASSED
tests/test_security_review_fixes.py::test_scheduled_and_manual_runs_share_one_lock 2026-12-30T03:27:04.228307Z [info     ] Security analysis skipped: a run (Run now) is still going
PASSED
tests/test_security_review_fixes.py::test_run_now_answers_before_the_ai_finishes 2026-12-30T03:27:05.045090Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:05.045879Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:05.095525Z [info     ] jt-glogarch started            config=/dev/shm/jtp/full/test_run_now_answers_before_th0/config.yaml database=/dev/shm/jtp/full/test_run_now_answers_before_th0/t.db python=3.10.12 version=1.64.0
2026-12-30T03:27:05.098807Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:27:05.099595Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:27:05.100186Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:27:05.103354Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:27:05.104455Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:27:05.105546Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:27:05.109582Z [info     ] Scheduler started
2026-12-30T03:27:05.109979Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:27:05.217880Z [info     ] API Audit listener started     allowed_ips=['127.0.0.1', '::1'] port=8991
2026-12-30T03:27:05.235784Z [info     ] Sigma rules converted again after the upgrade rules_changed=0
2026-12-30T03:27:05.346498Z [warning  ] Resource cache refresh failed - audit target names will be stale error='All connection attempts failed'
2026-12-30T03:27:05.453281Z [info     ] Audit                          action=security_run_now detail='server=' ip=testclient user=localadmin
2026-12-30T03:27:05.459068Z [warning  ] Token cache refresh failed - token users will fall back to IP resolution error='All connection attempts failed'
2026-12-30T03:27:05.587128Z [info     ] API Audit listener stopped
2026-12-30T03:27:05.591956Z [info     ] Scheduler stopped
PASSED
tests/test_security_review_fixes.py::test_one_unparsable_network_asset_does_not_break_risk PASSED
tests/test_security_review_fixes.py::test_unverified_addresses_compare_whole_addresses_and_drop_ports PASSED
tests/test_security_review_fixes.py::test_no_leading_wildcard_term_reaches_mcp_graylog PASSED
tests/test_security_review_fixes.py::test_an_unexpected_llm_error_still_leaves_a_row 2026-12-30T03:27:05.708797Z [warning  ] Incident AI analysis failed    error='connection reset' incident=1
PASSED
tests/test_security_review_fixes.py::test_confirm_dialogs_escape_user_text PASSED
tests/test_security_review_fixes.py::test_case_report_cannot_carry_links_or_html PASSED
tests/test_security_risk.py::test_normalize_asset[ip- 10.0.0.5 -10.0.0.5] PASSED
tests/test_security_risk.py::test_normalize_asset[ip-2001:DB8::1-2001:db8::1] PASSED
tests/test_security_risk.py::test_normalize_asset[cidr-10.1.2.3/24-10.1.2.0/24] PASSED
tests/test_security_risk.py::test_normalize_asset[host-DC1-dc1] PASSED
tests/test_security_risk.py::test_normalize_asset[account-Administrator-administrator] PASSED
tests/test_security_risk.py::test_normalize_asset[ip-10.0.0.999-None] PASSED
tests/test_security_risk.py::test_normalize_asset[cidr-nope-None] PASSED
tests/test_security_risk.py::test_normalize_asset[host-two words-None] PASSED
tests/test_security_risk.py::test_normalize_asset[host-<script>-None] PASSED
tests/test_security_risk.py::test_normalize_asset[printer-x-None] PASSED
tests/test_security_risk.py::test_match_asset[10.0.5.10-3] PASSED
tests/test_security_risk.py::test_match_asset[10.0.5.11-2] PASSED
tests/test_security_risk.py::test_match_asset[10.9.9.9-1] PASSED
tests/test_security_risk.py::test_match_asset[192.168.9.9-None] PASSED
tests/test_security_risk.py::test_match_asset[Administrator-4] PASSED
tests/test_security_risk.py::test_match_asset[DC1-5] PASSED
tests/test_security_risk.py::test_match_asset[ET SCAN NMAP-None] PASSED
tests/test_security_risk.py::test_match_asset[2001:db8::1-None] PASSED
tests/test_security_risk.py::test_score_is_explained_and_ranked PASSED
tests/test_security_risk.py::test_assets_in_the_db PASSED
tests/test_security_risk.py::test_api_assets_risk_and_audit 2026-12-30T03:27:06.863632Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:06.864491Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:07.000791Z [info     ] Audit                          action=security_asset_saved detail='asset=1 cidr=10.0.5.0/24 criticality=critical' ip=testclient user=localadmin
2026-12-30T03:27:07.028268Z [info     ] Audit                          action=security_asset_saved detail='asset=2 ip=10.0.5.10 criticality=medium' ip=testclient user=localadmin
2026-12-30T03:27:07.192138Z [info     ] Audit                          action=security_assets_imported detail='saved=2 errors=1' ip=testclient user=localadmin
2026-12-30T03:27:07.211531Z [info     ] Audit                          action=security_asset_deleted detail='asset=1 cidr=10.0.5.0/24' ip=testclient user=localadmin
PASSED
tests/test_security_risk.py::test_evidence_and_tool_know_the_asset PASSED
tests/test_security_risk.py::test_page_escapes_assets_and_entities PASSED
tests/test_security_risk.py::test_i18n_keys_exist_in_every_language PASSED
tests/test_security_risk.py::test_a_benign_verdict_lowers_the_score_only_when_it_can_be_trusted PASSED
tests/test_security_risk.py::test_the_stored_verdict_says_whether_its_evidence_was_complete PASSED
tests/test_security_settings_ui.py::test_only_fields_used_by_the_schedule_alone_are_locked_with_it PASSED
tests/test_security_settings_ui.py::test_every_locked_field_and_switch_exists_in_the_form PASSED
tests/test_security_settings_ui.py::test_the_save_result_is_shown_next_to_the_button_and_cleared_by_an_edit PASSED
tests/test_security_settings_ui.py::test_a_disabled_select_skin_does_not_open PASSED
tests/test_security_settings_ui.py::test_with_the_schedule_off_the_form_says_run_now_still_uses_the_rest PASSED
tests/test_security_sigma.py::test_conversion[  s: {event_outcome: failure}\n  condition: s-event_outcome:"failure"] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: x, b: 'y z'}\n  condition: s-(a:"x" AND b:"y z")] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: [x, y]}\n  condition: s-(a:"x" OR a:"y")] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|all: [x, y]}\n  condition: s-(a:"x" AND a:"y")] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|startswith: adm}\n  condition: s-a:adm*] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|endswith: '.exe'}\n  condition: s-a:/.*\\.exe/] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|contains: 'x y'}\n  condition: s-a:/.*x y.*/] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: 'ad*min'}\n  condition: s-a:ad*min] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: '*min'}\n  condition: s-a:/.*min/] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: 'C:\\\\Win dows\\\\x?'}\n  condition: s-a:C\\:\\\\Win\\ dows\\\\x?] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: 'lit\\*eral'}\n  condition: s-a:"lit*eral"] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: null}\n  condition: s-(*:* AND NOT _exists_:a)] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|exists: true}\n  condition: s-_exists_:a] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: [null, x]}\n  condition: s-((*:* AND NOT _exists_:a) OR a:"x")] PASSED
tests/test_security_sigma.py::test_conversion[  sel: {a: 1}\n  f: {b: 2}\n  condition: not f or sel-((*:* AND NOT b:2) OR a:1)] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|exists: false}\n  condition: s-(*:* AND NOT _exists_:a)] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|re: mimikatz}\n  condition: s-a:/.*(mimikatz).*/] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|re: '^ab$'}\n  condition: s-a:/(ab)/] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|re: 'x\\/y'}\n  condition: s-a:/.*(x\\/y).*/] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|startswith: 'foo\\*bar'}\n  condition: s-a:foo\\*bar*] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|startswith: '>foo'}\n  condition: s-a:\\>foo*] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: x}\n  _f: {b: y}\n  condition: all of them-a:"x"] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|gte: 5}\n  condition: s-a:>=5] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: 4625}\n  condition: s-a:4625] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a|re: 'ab+c/d'}\n  condition: s-a:/.*(ab+c\\/d).*/] PASSED
tests/test_security_sigma.py::test_conversion[  s: ['Failed password', '*session opened*']\n  condition: s-(message:"Failed password" OR message:"session opened")] PASSED
tests/test_security_sigma.py::test_conversion[  s: [{a: x}, {b: y}]\n  condition: s-(a:"x" OR b:"y")] PASSED
tests/test_security_sigma.py::test_conversion[  sel: {a: x}\n  f: {b: y}\n  condition: sel and not f-(a:"x" AND (*:* AND NOT b:"y"))] PASSED
tests/test_security_sigma.py::test_conversion[  s1: {a: x}\n  s2: {b: y}\n  condition: 1 of s*-(a:"x" OR b:"y")] PASSED
tests/test_security_sigma.py::test_conversion[  s1: {a: x}\n  s2: {b: y}\n  condition: all of them-(a:"x" AND b:"y")] PASSED
tests/test_security_sigma.py::test_conversion[  s1: {a: x}\n  s2: {b: y}\n  s3: {c: z}\n  condition: (s1 or s2) and not s3-((a:"x" OR b:"y") AND (*:* AND NOT c:"z"))] PASSED
tests/test_security_sigma.py::test_conversion[  s: {a: x}\n  condition: [s, s]-(a:"x" OR a:"x")] PASSED
tests/test_security_sigma.py::test_message_is_text_not_a_keyword PASSED
tests/test_security_sigma.py::test_field_map_and_names PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|expand: x}\n  condition: s-modifier 'expand'] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|fieldref: b}\n  condition: s-modifier 'fieldref'] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|re|m: x}\n  condition: s-modifier 'm'] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a: x}\n  condition: s | count() > 5-aggregation] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a: x}\n  condition: s near t-cannot read the condition after] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a: x}\n  condition: t-not a selection] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a: x}\n  condition: 1 of x*-no selection matches] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a: x}\n  condition: (s-not closed] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: ['a*b']\n  condition: s-wildcards inside a keyword] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|gt: x}\n  condition: s-takes a number] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {}\n  condition: s-empty selection] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a: x}-no condition] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[detection:\n  s: {a: x}\n  condition: s-no title] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\n-no detection] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: a\ndetection: {s: {a: x}, condition: s}\n---\ntitle: b\ndetection: {s: {a: x}, condition: s}-one Sigma rule] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[: : :-Not valid YAML] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|re: '(?=x)y'}\n  condition: s-PCRE syntax] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|re: 'x\\b'}\n  condition: s-PCRE syntax] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|re: 'a^b'}\n  condition: s-anchors are only supported] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {'-x': 1}\n  condition: s-usable Graylog field] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a: x}\n  condition: 1 of-ends too early] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a: ''}\n  condition: s-empty value] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {message|startswith: x}\n  condition: s-only |contains] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {message: x}\n  condition: s-only |contains] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|cidr: 10.0.0}\n  condition: s-takes a network such as] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {message|cidr: 10.0.0.0/8}\n  condition: s-a network cannot be matched] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|cidr: '::/3'}\n  condition: s-this IPv6 network] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|cidr|contains: 10.0.0.0/8}\n  condition: s-not supported together] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|contains|i: x}\n  condition: s-not supported together] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|wide: x}\n  condition: s-not supported together] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|base64|wide: x}\n  condition: s-not supported together] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|base64|base64offset|contains: xyz}\n  condition: s-not supported together] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|base64offset: abcd}\n  condition: s-needs |contains] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|base64offset|contains: a}\n  condition: s-too short] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|base64: 'a*b'}\n  condition: s-without wildcards] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {message|base64|contains: abcd}\n  condition: s-part of a base64 text] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {'|contains|re': x}\n  condition: s-not supported together] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {'|re': x}\n  condition: s-keywords only take |all] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|re: '\\w{400}'}\n  condition: s-too large for OpenSearch] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|re: 'x.{2,128} y'}\n  t: {b: 1}\n  condition: t and not s-too large for OpenSearch] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|re: 'x.{2,128} y'}\n  t: {b: 1}\n  condition: not (t and 1 of s*)-too large for OpenSearch] PASSED
tests/test_security_sigma.py::test_refused_with_a_reason[title: t\ndetection:\n  s: {a|contains: 'x????????????????????y'}\n  condition: s-too large for OpenSearch] PASSED
tests/test_security_sigma.py::test_an_expression_too_large_is_searched_wider_and_says_so PASSED
tests/test_security_sigma.py::test_modifiers_with_an_encoding_or_another_spelling PASSED
tests/test_security_sigma.py::test_networks_match_both_field_types PASSED
tests/test_security_sigma.py::test_keywords_that_must_all_be_there PASSED
tests/test_security_sigma.py::test_rule_metadata_and_attack_tags PASSED
tests/test_security_sigma.py::test_engine_runs_enabled_rules_per_group PASSED
tests/test_security_sigma.py::test_db_rules_and_results PASSED
tests/test_security_sigma.py::test_notification_uses_the_rule_title PASSED
tests/test_security_sigma.py::test_api_flow 2026-12-30T03:27:10.056358Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:10.057344Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:10.245433Z [info     ] Audit                          action=security_sigma_added detail='rule=1 title=Admin failures' ip=testclient user=localadmin
2026-12-30T03:27:10.337175Z [info     ] Audit                          action=security_sigma_updated detail='rule=1 enabled=True' ip=testclient user=localadmin
2026-12-30T03:27:10.358574Z [info     ] Audit                          action=security_sigma_added detail='rule=2 title=Second' ip=testclient user=localadmin
2026-12-30T03:27:10.434215Z [info     ] Audit                          action=security_sigma_fieldmap detail='fields=1 rules_reconverted=2' ip=testclient user=localadmin
2026-12-30T03:27:10.669907Z [info     ] Audit                          action=security_sigma_deleted detail='rule=1 title=Admin failures' ip=testclient user=localadmin
PASSED
tests/test_security_sigma.py::test_incident_from_a_rule_shows_its_title_and_techniques 2026-12-30T03:27:11.518779Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:11.520099Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_sigma.py::test_page_escapes_rules PASSED
tests/test_security_sigma.py::test_i18n_keys_exist_in_every_language PASSED
tests/test_security_sigma.py::test_a_rule_is_limited_to_the_logs_its_logsource_names PASSED
tests/test_security_silent.py::test_off_by_default PASSED
tests/test_security_silent.py::test_silent_sources_two_windows_and_thresholds PASSED
tests/test_security_silent.py::test_min_count_is_configurable PASSED
tests/test_security_silent.py::test_a_truncated_recent_list_proves_nothing PASSED
tests/test_security_silent.py::test_a_failed_query_is_recorded_not_fatal PASSED
tests/test_security_silent.py::test_attack_and_labels PASSED
tests/test_security_suppress.py::test_normalize_entity PASSED
tests/test_security_suppress.py::test_matching PASSED
tests/test_security_suppress.py::test_apply_counts_hits PASSED
tests/test_security_suppress.py::test_api 2026-12-30T03:27:12.752006Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:12.752867Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:13.035727Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=* detector=waf_scanner entity=10.9.1.0/24 days=30 condition=- reason=internal scanner' ip=testclient user=localadmin
2026-12-30T03:27:13.037379Z [info     ] Audit                          action=security_incident_status detail='incident=1 status=closed (suppressed)' ip=testclient user=localadmin
2026-12-30T03:27:13.064206Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=* detector=waf_scanner entity=10.9.1.0/24 days=never condition=- reason=renewed' ip=testclient user=localadmin
2026-12-30T03:27:13.101300Z [info     ] Audit                          action=security_suppression_added detail='id=2 server=* detector=* entity=scanner01 days=7 condition=- reason=r' ip=testclient user=localadmin
2026-12-30T03:27:13.131398Z [info     ] Audit                          action=security_suppression_added detail='id=3 server=s1 detector=sigma:12 entity=h days=1 condition=- reason=r' ip=testclient user=localadmin
2026-12-30T03:27:13.174932Z [info     ] Audit                          action=security_suppression_removed detail='id=1 server=* detector=waf_scanner entity=10.9.1.0/24' ip=testclient user=localadmin
PASSED
tests/test_security_suppress.py::test_runner_drops_suppressed_findings_and_counts_them 2026-12-30T03:27:13.280654Z [info     ] Security analysis finished     findings=1 notified=1 queries=2 server=s1 source=scheduled status=ok suppressed=1
PASSED
tests/test_security_suppress.py::test_prune_keeps_live_and_recently_expired PASSED
tests/test_security_suppress.py::test_an_entry_before_any_incident 2026-12-30T03:27:14.788534Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:14.791102Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:14.903179Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=* detector=auth_bruteforce entity=192.0.2.10 days=30 condition=- reason=scanner' ip=testclient user=localadmin
2026-12-30T03:27:14.936610Z [info     ] Audit                          action=security_suppression_added detail='id=2 server=* detector=* entity=192.0.2.10 days=30 condition=- reason=scanner' ip=testclient user=localadmin
2026-12-30T03:27:14.981347Z [info     ] Audit                          action=security_suppression_added detail='id=3 server=* detector=sigma:1 entity=192.0.2.10 days=30 condition=- reason=scanner' ip=testclient user=localadmin
2026-12-30T03:27:15.002826Z [info     ] Audit                          action=security_suppression_added detail='id=4 server=* detector=corr:1 entity=192.0.2.10 days=30 condition=- reason=scanner' ip=testclient user=localadmin
PASSED
tests/test_security_suppress.py::test_ui_wiring_and_labels PASSED
tests/test_security_suppress.py::test_addresses_compare_in_canonical_form PASSED
tests/test_security_suppress.py::test_mapped_ipv6_cannot_get_around_the_width_limit 2026-12-30T03:27:15.200584Z [warning  ] Too wide suppression network ignored entity=::ffff:0:0/96 id=9
PASSED
tests/test_security_suppress.py::test_an_entity_with_a_slash_that_is_not_a_network_is_exact PASSED
tests/test_security_suppress.py::test_closing_through_a_suppression_only_closes_what_it_covers 2026-12-30T03:27:16.041810Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:16.042762Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:16.155957Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=* detector=waf_scanner entity=10.9.1.5 days=1 condition=- reason=r' ip=testclient user=localadmin
2026-12-30T03:27:16.212853Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=* detector=waf_scanner entity=10.9.1.5 days=1 condition=- reason=r' ip=testclient user=localadmin
2026-12-30T03:27:16.273213Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=* detector=waf_scanner entity=10.9.1.5 days=1 condition=- reason=r' ip=testclient user=localadmin
2026-12-30T03:27:16.310081Z [info     ] Audit                          action=security_suppression_added detail='id=1 server=* detector=waf_scanner entity=10.9.1.5 days=1 condition=- reason=r' ip=testclient user=localadmin
PASSED
tests/test_security_ui_strip.py::test_the_status_strip_has_one_labelled_item_each_and_no_separators PASSED
tests/test_security_ui_strip.py::test_the_open_high_number_opens_the_filtered_list PASSED
tests/test_security_ui_strip.py::test_the_sigma_tabs_say_installed_and_installable PASSED
tests/test_security_ui_strip.py::test_sigma_rules_and_library_sit_behind_one_switch PASSED
tests/test_security_ui_strip.py::test_texts_no_longer_say_the_rules_card_is_above PASSED
tests/test_security_ui_strip.py::test_the_enable_control_is_a_one_line_switch PASSED
tests/test_security_upkeep.py::test_every_query_of_a_run_is_timed PASSED
tests/test_security_upkeep.py::test_a_failed_query_is_timed_too PASSED
tests/test_security_upkeep.py::test_time_is_averaged_over_the_runs_that_measured_it PASSED
tests/test_security_upkeep.py::test_an_older_database_gets_the_column PASSED
tests/test_security_upkeep.py::test_advice PASSED
tests/test_security_upkeep.py::test_harmless_counts_one_answer_per_incident_and_the_persons_word PASSED
tests/test_security_upkeep.py::test_four_answers_are_not_a_share PASSED
tests/test_security_upkeep.py::test_only_the_last_30_days_count PASSED
tests/test_security_upkeep.py::test_shared_queries_are_added_up_once PASSED
tests/test_security_upkeep.py::test_what_needs_a_look_comes_first PASSED
tests/test_security_upkeep.py::test_the_page_reads_it 2026-12-30T03:27:18.477856Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:18.478894Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_security_upkeep.py::test_every_advice_has_its_words PASSED
tests/test_security_usage.py::test_new_detections_are_off_and_registered PASSED
tests/test_security_usage.py::test_presets_only_use_known_keys_and_are_valid PASSED
tests/test_security_usage.py::test_service_names[svc_backup-True] PASSED
tests/test_security_usage.py::test_service_names[CORP\\SVC_sql-True] PASSED
tests/test_security_usage.py::test_service_names[svc_web@corp.example-True] PASSED
tests/test_security_usage.py::test_service_names[Backup-True] PASSED
tests/test_security_usage.py::test_service_names[backup2-False] PASSED
tests/test_security_usage.py::test_service_names[mysvc_x-False] PASSED
tests/test_security_usage.py::test_service_names[a.b-True] PASSED
tests/test_security_usage.py::test_service_names[axb-False] PASSED
tests/test_security_usage.py::test_account_names_are_checked PASSED
tests/test_security_usage.py::test_service_account_without_a_list_says_so PASSED
tests/test_security_usage.py::test_service_interactive PASSED
tests/test_security_usage.py::test_first_admin_learns_the_site_then_reports_once PASSED
tests/test_security_usage.py::test_first_admin_after_a_long_time_and_after_a_gap PASSED
tests/test_security_usage.py::test_windows_account_and_query_follow_the_map PASSED
tests/test_security_usage.py::test_files_and_dns_are_counted_from_one_aggregation_each PASSED
tests/test_security_usage.py::test_far_more_than_usual_is_reported PASSED
tests/test_security_usage.py::test_new_keys_wait_for_the_series_not_for_themselves PASSED
tests/test_security_usage.py::test_outbound_counts_external_only_and_keeps_quiet_hosts PASSED
tests/test_security_usage.py::test_outbound_says_why_it_cannot_work[fail0-stored as text] PASSED
tests/test_security_usage.py::test_outbound_says_why_it_cannot_work[None-no number of bytes] PASSED
tests/test_security_usage.py::test_outbound_says_why_it_cannot_work[fail2-HTTP 500] PASSED
tests/test_security_usage.py::test_window_length_does_not_change_the_rate PASSED
tests/test_security_usage.py::test_sum_fetch_shape PASSED
tests/test_security_wazuh.py::test_everything_is_off_by_default PASSED
tests/test_security_wazuh.py::test_devices_and_agents_are_read_and_described PASSED
tests/test_security_wazuh.py::test_a_list_that_cannot_be_read_or_shrinks_keeps_the_previous_one 2026-12-30T03:27:20.171482Z [warning  ] A jt-ipam list was not refreshed; the previous one stays error='jt-ipam returned 1 devices where 40 were kept; the previous list stays' what=devices
2026-12-30T03:27:20.171809Z [warning  ] A jt-ipam list was not refreshed; the previous one stays error='jt-ipam answered HTTP 403' what=agents
PASSED
tests/test_security_wazuh.py::test_a_cut_list_is_asked_per_type_and_never_says_no_agent 2026-12-30T03:27:20.235054Z [warning  ] A jt-ipam list was cut         read=3 total=3 what=agents
PASSED
tests/test_security_wazuh.py::test_two_hosts_with_one_short_name_give_no_agent PASSED
tests/test_security_wazuh.py::test_suggestions PASSED
tests/test_security_wazuh.py::test_blind_spots_name_silent_devices_and_assets_without_agent PASSED
tests/test_security_wazuh.py::test_vulnerabilities_are_kept_until_solved PASSED
tests/test_security_wazuh.py::test_reading_goes_on_where_a_full_run_stopped 2026-12-30T03:27:20.615156Z [warning  ] More vulnerability events in one second than one run reads at=2026-12-28T18:30:00Z server=s1
PASSED
tests/test_security_wazuh.py::test_rows_fetch_reads_pages_and_says_when_more_wait PASSED
tests/test_security_wazuh.py::test_vulnerable_and_exposed_hosts_rank_higher PASSED
tests/test_security_wazuh.py::test_an_address_outside_is_never_told_it_has_no_agent PASSED
tests/test_security_wazuh.py::test_api_suggestions_are_added_only_when_sent 2026-12-30T03:27:21.566679Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:21.568033Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:21.627636Z [info     ] Audit                          action=ipam_assets_refreshed detail='devices=6 error= agents=3 error=' ip=testclient user=localadmin
2026-12-30T03:27:21.704949Z [info     ] Audit                          action=security_assets_imported detail='saved=1 errors=2' ip=testclient user=localadmin
2026-12-30T03:27:21.786096Z [warning  ] A jt-ipam list was not refreshed; the previous one stays error='jt-ipam answered HTTP 403' what=agents
2026-12-30T03:27:21.786970Z [info     ] Audit                          action=ipam_assets_refreshed detail='devices=6 error= agents=3 error=jt-ipam answered HTTP 403' ip=testclient user=localadmin
PASSED
tests/test_security_wazuh.py::test_entity_page_shows_the_host PASSED
tests/test_security_wazuh.py::test_wazuh_alert_severity PASSED
tests/test_sensitive_notify_body.py::test_single_entry_renders_with_ip PASSED
tests/test_sensitive_notify_body.py::test_missing_ip_falls_back_to_user_only PASSED
tests/test_sensitive_notify_body.py::test_same_user_two_ips_does_not_merge PASSED
tests/test_sensitive_notify_body.py::test_same_user_same_ip_merges_with_count PASSED
tests/test_sensitive_notify_body.py::test_no_target_omits_brackets PASSED
tests/test_sensitive_notify_body.py::test_truncates_after_five_groups PASSED
tests/test_settings_api.py::test_fresh_install_redirects_to_setup PASSED
tests/test_settings_api.py::test_config_endpoints_require_auth PASSED
tests/test_settings_api.py::test_admin_password_requires_setup_session PASSED
tests/test_settings_api.py::test_setup_admin_password_short_rejected PASSED
tests/test_settings_api.py::test_setup_flow_then_gate_closes 2026-12-30T03:27:25.631264Z [info     ] Audit                          action=config_server_saved detail='server=gl url=http://x:9000' ip=testclient user=-
2026-12-30T03:27:25.785890Z [info     ] Audit                          action=setup_admin_password detail='First-run admin password set' ip=testclient user=localadmin
PASSED
tests/test_settings_api.py::test_wizard_reorder_config_written_before_admin_password 2026-12-30T03:27:26.473858Z [info     ] Audit                          action=config_server_saved detail='server=gl url=http://x:9000' ip=testclient user=-
2026-12-30T03:27:26.500283Z [info     ] Audit                          action=config_opensearch_saved detail='hosts=1' ip=testclient user=-
2026-12-30T03:27:26.524065Z [info     ] Audit                          action=archive_path_changed detail='/data/graylog-archives → /dev/shm/jtp/full/test_wizard_reorder_config_wri0/arch' ip=testclient user=-
2026-12-30T03:27:26.643526Z [info     ] Audit                          action=setup_admin_password detail='First-run admin password set' ip=testclient user=localadmin
PASSED
tests/test_settings_api.py::test_server_masking_and_secret_reconcile 2026-12-30T03:27:27.525275Z [info     ] Audit                          action=setup_admin_password detail='First-run admin password set' ip=testclient user=localadmin
2026-12-30T03:27:27.551503Z [info     ] Audit                          action=config_server_saved detail='server=gl url=http://x:9000' ip=testclient user=localadmin
2026-12-30T03:27:27.591819Z [info     ] Audit                          action=config_server_saved detail='server=gl url=http://y:9000' ip=testclient user=localadmin
PASSED
tests/test_settings_api.py::test_server_delete_reassigns_default 2026-12-30T03:27:28.371437Z [info     ] Audit                          action=setup_admin_password detail='First-run admin password set' ip=testclient user=localadmin
2026-12-30T03:27:28.402488Z [info     ] Audit                          action=config_server_saved detail='server=a url=http://a:9000' ip=testclient user=localadmin
2026-12-30T03:27:28.438058Z [info     ] Audit                          action=config_server_saved detail='server=b url=http://b:9000' ip=testclient user=localadmin
2026-12-30T03:27:28.467656Z [info     ] Audit                          action=config_server_deleted detail='server=a' ip=testclient user=localadmin
PASSED
tests/test_settings_api.py::test_opensearch_save_and_mask 2026-12-30T03:27:29.978862Z [info     ] Audit                          action=setup_admin_password detail='First-run admin password set' ip=testclient user=localadmin
2026-12-30T03:27:30.037593Z [info     ] Audit                          action=config_opensearch_saved detail='hosts=1' ip=testclient user=localadmin
2026-12-30T03:27:30.101939Z [info     ] Audit                          action=config_opensearch_saved detail='hosts=1' ip=testclient user=localadmin
PASSED
tests/test_settings_api.py::test_login_with_empty_servers_does_not_500 PASSED
tests/test_settings_api.py::test_report_download_rejects_path_outside_reports_dir 2026-12-30T03:27:31.602943Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:31.603867Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_settings_api.py::test_login_iterates_all_servers_then_localadmin 2026-12-30T03:27:32.217267Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:32.218331Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_settings_api.py::test_upgrade_existing_servers_skip_wizard PASSED
tests/test_settings_api.py::test_upgrade_partial_edit_preserves_untouched_fields 2026-12-30T03:27:33.812680Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:33.813614Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:33.967106Z [info     ] Audit                          action=config_server_saved detail='server=legacy url=http://newhost:9000' ip=testclient user=localadmin
PASSED
tests/test_settings_rev.py::test_the_second_save_is_held_back_and_names_the_first 2026-12-30T03:27:35.350433Z [info     ] Audit                          action=login_success detail='User: alice @ s1' ip=testclient user=alice
2026-12-30T03:27:35.461035Z [info     ] Audit                          action=login_success detail='User: bob @ s1' ip=testclient user=bob
2026-12-30T03:27:35.548338Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://10.0.0.1:9000 host=10.0.0.1' ip=testclient user=alice
2026-12-30T03:27:35.569667Z [info     ] Settings save refused: changed since the form was opened by=alice form=import
2026-12-30T03:27:35.594927Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://10.0.0.1:9000 host=10.0.0.2' ip=testclient user=bob
2026-12-30T03:27:35.597910Z [info     ] Audit                          action=settings_overwritten detail='form=import' ip=testclient user=bob
2026-12-30T03:27:35.620500Z [info     ] Settings save refused: changed since the form was opened by=bob form=import
PASSED
tests/test_settings_rev.py::test_saving_twice_from_the_same_page_and_other_forms_do_not_collide 2026-12-30T03:27:36.311535Z [info     ] Audit                          action=login_success detail='User: alice @ s1' ip=testclient user=alice
2026-12-30T03:27:36.363485Z [info     ] Audit                          action=login_success detail='User: bob @ s1' ip=testclient user=bob
2026-12-30T03:27:36.430729Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://10.0.0.1:9000 host=10.0.0.1' ip=testclient user=alice
2026-12-30T03:27:36.460823Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://10.0.0.1:9000 host=10.0.0.1' ip=testclient user=alice
2026-12-30T03:27:36.505134Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://10.0.0.1:9000 host=10.0.0.1' ip=testclient user=alice
2026-12-30T03:27:36.521726Z [info     ] Audit                          action=config_opensearch_saved detail='hosts=1' ip=testclient user=bob
PASSED
tests/test_settings_rev.py::test_the_parts_of_the_security_settings_are_separate 2026-12-30T03:27:37.135504Z [info     ] Audit                          action=login_success detail='User: alice @ s1' ip=testclient user=alice
2026-12-30T03:27:37.195945Z [info     ] Audit                          action=login_success detail='User: bob @ s1' ip=testclient user=bob
2026-12-30T03:27:37.285227Z [info     ] Audit                          action=security_ti_settings detail='enabled=False feeds=tor_exit every=24h' ip=testclient user=bob
PASSED
tests/test_settings_rev.py::test_no_header_and_a_restart_work_as_before 2026-12-30T03:27:37.845839Z [info     ] Audit                          action=login_success detail='User: alice @ s1' ip=testclient user=alice
2026-12-30T03:27:37.885329Z [info     ] Audit                          action=login_success detail='User: bob @ s1' ip=testclient user=bob
2026-12-30T03:27:37.921953Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://10.0.0.1:9000 host=10.0.0.1' ip=testclient user=bob
2026-12-30T03:27:37.939392Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://10.0.0.1:9000 host=10.0.0.1' ip=testclient user=alice
PASSED
tests/test_settings_rev.py::test_a_change_nobody_can_be_named_for 2026-12-30T03:27:38.404319Z [info     ] Audit                          action=login_success detail='User: alice @ s1' ip=testclient user=alice
2026-12-30T03:27:38.452044Z [info     ] Audit                          action=login_success detail='User: bob @ s1' ip=testclient user=bob
2026-12-30T03:27:38.497381Z [info     ] Audit                          action=config_import_defaults_saved detail='api_url=http://10.0.0.1:9000 host=10.0.0.1' ip=testclient user=bob
2026-12-30T03:27:38.517627Z [info     ] Settings save refused: changed since the form was opened by=unknown form=import
PASSED
tests/test_settings_rev.py::test_a_revision_says_nothing_about_a_secret 2026-12-30T03:27:38.972914Z [info     ] Audit                          action=login_success detail='User: alice @ s1' ip=testclient user=alice
2026-12-30T03:27:39.015124Z [info     ] Audit                          action=login_success detail='User: bob @ s1' ip=testclient user=bob
PASSED
tests/test_settings_rev.py::test_every_settings_form_is_covered 2026-12-30T03:27:40.099221Z [info     ] Audit                          action=login_success detail='User: alice @ s1' ip=testclient user=alice
2026-12-30T03:27:40.136646Z [info     ] Audit                          action=login_success detail='User: bob @ s1' ip=testclient user=bob
PASSED
tests/test_settings_rev.py::test_the_page_asks_and_sends_again PASSED
tests/test_sigma_library.py::test_read_package PASSED
tests/test_sigma_library.py::test_package_limits PASSED
tests/test_sigma_library.py::test_only_github_hosts PASSED
tests/test_sigma_library.py::test_refresh_then_current 2026-12-30T03:27:40.846212Z [warning  ] Sigma library refresh failed   error='release r2026-07-01 has no sigma_all_rules.zip'
PASSED
tests/test_sigma_library.py::test_redirect_elsewhere_is_refused_and_library_kept 2026-12-30T03:27:40.945992Z [warning  ] Sigma library refresh failed   error="refusing to download from '198.51.100.7'"
PASSED
tests/test_sigma_library.py::test_added_rules_follow_upstream 2026-12-30T03:27:41.047280Z [info     ] Sigma rules updated from the library rules=1
2026-12-30T03:27:41.059725Z [info     ] Sigma rules updated from the library rules=1
PASSED
tests/test_sigma_library.py::test_a_new_converter_redoes_stored_rules_once 2026-12-30T03:27:41.197596Z [warning  ] A Sigma rule keeps its earlier query: the converter now refuses it reason="CommandLine|fieldref: modifier 'fieldref' is not supported" rule=Fieldref
2026-12-30T03:27:41.202863Z [info     ] Sigma rules converted again after the upgrade rules_changed=2
PASSED
tests/test_sigma_library.py::test_a_wider_query_carries_its_note PASSED
tests/test_sigma_library.py::test_api 2026-12-30T03:27:43.071679Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:27:43.072501Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:27:43.177581Z [info     ] Audit                          action=security_sigma_library_settings detail='enabled=True package=core+ auto_update=True' ip=testclient user=localadmin
2026-12-30T03:27:43.315483Z [info     ] Audit                          action=security_sigma_library_added detail='rules=1,2' ip=testclient user=localadmin
2026-12-30T03:27:43.397216Z [info     ] Audit                          action=security_sigma_updated detail='bulk enabled=True rules=1' ip=testclient user=localadmin
2026-12-30T03:27:43.416038Z [info     ] Audit                          action=security_sigma_updated detail='bulk enabled=False rules=1' ip=testclient user=localadmin
2026-12-30T03:27:43.499777Z [info     ] Audit                          action=security_sigma_fieldmap detail='fields=1 rules_reconverted=1' ip=testclient user=localadmin
PASSED
tests/test_sigma_library.py::test_reconversion_runs_when_the_service_starts 2026-12-30T03:27:43.579480Z [info     ] Bootstrapped auto-export from config.yaml cron='0 * * * *'
2026-12-30T03:27:43.579978Z [info     ] Bootstrapped auto-cleanup from config.yaml cron='0 3 * * *'
2026-12-30T03:27:43.580353Z [info     ] Bootstrapped auto-report-cleanup (720-day retention)
2026-12-30T03:27:43.580917Z [info     ] Schedule registered            cron='0 * * * *' cron_aps=None name=auto-export type=export
2026-12-30T03:27:43.581411Z [info     ] Schedule registered            cron='0 3 * * *' cron_aps=None name=auto-cleanup type=cleanup
2026-12-30T03:27:43.581853Z [info     ] Schedule registered            cron='0 4 * * *' cron_aps=None name=auto-report-cleanup type=report_cleanup
2026-12-30T03:27:43.584933Z [info     ] Scheduler started
2026-12-30T03:27:43.585367Z [info     ] Archive coverage               days=30 gaps=0 servers=0
2026-12-30T03:27:43.586520Z [warning  ] Sigma rules could not be converted again after the upgrade error='division by zero'
2026-12-30T03:27:43.692277Z [info     ] Scheduler stopped
PASSED
tests/test_sigma_library.py::test_schedule PASSED
tests/test_sigma_library.py::test_page_wiring PASSED
tests/test_sigma_library.py::test_version_txt_is_read_bounded PASSED
tests/test_sigma_library.py::test_yaml_aliases_are_refused_before_anything_expands PASSED
tests/test_sigma_library.py::test_one_odd_rule_does_not_stop_the_package PASSED
tests/test_sigma_library.py::test_regex_must_be_balanced[(-False] PASSED
tests/test_sigma_library.py::test_regex_must_be_balanced[a)-False] PASSED
tests/test_sigma_library.py::test_regex_must_be_balanced[[(]-True] PASSED
tests/test_sigma_library.py::test_regex_must_be_balanced[(a|b)-True] PASSED
tests/test_sigma_library.py::test_regex_must_be_balanced[[]x]-True] PASSED
tests/test_sigma_library.py::test_regex_must_be_balanced[[^]x]-True] PASSED
tests/test_sigma_library.py::test_regex_must_be_balanced[[ab-False] PASSED
tests/test_sigma_library.py::test_redirects_keep_to_port_443 PASSED
tests/test_sigma_library.py::test_a_download_has_an_overall_deadline PASSED
tests/test_sigma_regex.py::test_forms[abc-.*(abc).*] PASSED
tests/test_sigma_regex.py::test_forms[^abc$-abc] PASSED
tests/test_sigma_regex.py::test_forms[a"b&c<d>e#f@g~h-None] PASSED
tests/test_sigma_regex.py::test_forms[^\\d+$-[0-9]+] PASSED
tests/test_sigma_regex.py::test_forms[^a+?b*?$-a+b*] PASSED
tests/test_sigma_regex.py::test_same_meaning[^a|b$-texts0] PASSED
tests/test_sigma_regex.py::test_same_meaning[(x|)y-texts1] PASSED
tests/test_sigma_regex.py::test_same_meaning[\\w{2}\\s\\W-texts2] PASSED
tests/test_sigma_regex.py::test_same_meaning[(?i)PoWer-texts3] PASSED
tests/test_sigma_regex.py::test_same_meaning[[^a-c]\\.exe$-texts4] PASSED
tests/test_sigma_regex.py::test_same_meaning[^(a|bc)+$-texts5] PASSED
tests/test_sigma_regex.py::test_same_meaning[a{2,3}?b-texts6] PASSED
tests/test_sigma_regex.py::test_same_meaning[\\x41\\t[\\d\\-]-texts7] PASSED
tests/test_sigma_regex.py::test_same_meaning[(^x|y)z-texts8] PASSED
tests/test_sigma_regex.py::test_ignore_case_reaches_classes PASSED
tests/test_sigma_regex.py::test_refused[a(?=b)] PASSED
tests/test_sigma_regex.py::test_refused[a(?!b)] PASSED
tests/test_sigma_regex.py::test_refused[(?<=a)b] PASSED
tests/test_sigma_regex.py::test_refused[(a)\\1] PASSED
tests/test_sigma_regex.py::test_refused[a\\b] PASSED
tests/test_sigma_regex.py::test_refused[a++] PASSED
tests/test_sigma_regex.py::test_refused[[[:alpha:]]] PASSED
tests/test_sigma_regex.py::test_refused[(?P<n>a)] PASSED
tests/test_sigma_regex.py::test_refused[a\\Z] PASSED
tests/test_sigma_regex.py::test_refused[(a] PASSED
tests/test_sigma_regex.py::test_refused[a)] PASSED
tests/test_sigma_regex.py::test_refused[[a] PASSED
tests/test_sigma_regex.py::test_refused[*a] PASSED
tests/test_sigma_regex.py::test_refused[a\\] PASSED
tests/test_sigma_regex.py::test_refused[\\pL] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[cpi .{2,15} -Destination-True] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[cpi .{2,21} -Destination-False] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[cpi .{2,128} -Destination-False] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[a.{10}b-True] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[a.{12}b-False] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[^\\w{900}$-True] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[\\w{400}-False] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[(foo|bar).{1,30}(foo|qux)-False] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx-False] PASSED
tests/test_sigma_regex.py::test_too_large_is_refused_not_silent[xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx-False] PASSED
tests/test_sigma_regex.py::test_a_wider_expression_loses_no_match[(Copy-Item|cpi) .{2,128} -Destination .{1,32}\\\\Windows\\\\(System32|SysWOW64)] PASSED
tests/test_sigma_regex.py::test_a_wider_expression_loses_no_match[a.{12}b] PASSED
tests/test_sigma_regex.py::test_a_wider_expression_loses_no_match[(^|x)a.{2,90}b.{1,90}c$] PASSED
tests/test_sigma_regex.py::test_a_wider_expression_loses_no_match[^a.{3,40}(b.{1,40}c|d)$] PASSED
tests/test_sigma_regex.py::test_a_wider_expression_loses_no_match[(foo|bar).{1,30}(foo|qux)] PASSED
tests/test_sigma_regex.py::test_only_what_is_too_large_is_widened PASSED
tests/test_sigma_regex.py::test_effort_stops_early PASSED
tests/test_sizing_and_adaptive.py::test_xmx_parsing PASSED
tests/test_sizing_and_adaptive.py::test_colocated_heavy_matches_field_calibration PASSED
tests/test_sizing_and_adaptive.py::test_swap_in_use_is_critical PASSED
tests/test_sizing_and_adaptive.py::test_archive_only_node_is_modest PASSED
tests/test_sizing_and_adaptive.py::test_heaps_over_60pct_flagged PASSED
tests/test_sizing_and_adaptive.py::test_recommended_heaps_leave_room_for_page_cache PASSED
tests/test_sizing_and_adaptive.py::test_batch_shrinks_under_pressure_and_recovers PASSED
tests/test_sizing_and_adaptive.py::test_batch_never_below_floor PASSED
tests/test_sizing_and_adaptive.py::test_normal_memory_leaves_batch_alone PASSED
tests/test_sizing_and_adaptive.py::test_importer_iterates_archives_lazily PASSED
tests/test_sizing_and_adaptive.py::test_archive_disk_flags_retention_the_disk_cannot_hold PASSED
tests/test_sizing_and_adaptive.py::test_archive_disk_ok_when_retention_fits PASSED
tests/test_sizing_and_adaptive.py::test_archive_disk_absent_without_a_measured_rate PASSED
tests/test_srv_messages.py::test_catalog_is_present_in_every_language PASSED
tests/test_srv_messages.py::test_translations_keep_every_placeholder PASSED
tests/test_srv_messages.py::test_every_template_still_exists_in_the_backend PASSED
tests/test_srv_messages.py::test_every_template_translates_in_both_languages PASSED
tests/test_srv_messages.py::test_real_job_notes_translate PASSED
tests/test_srv_messages.py::test_unknown_text_and_english_are_left_alone PASSED
tests/test_srv_messages.py::test_ui_routes_server_text_through_the_translator PASSED
tests/test_startup_recovery.py::test_recover_stuck_importing PASSED
tests/test_startup_recovery.py::test_recover_stuck_importing_noop_when_clean PASSED
tests/test_static_sweeps.py::test_no_undefined_python_names PASSED
tests/test_static_sweeps.py::test_no_local_import_shadowing_module_imports PASSED
tests/test_static_sweeps.py::test_i18n_keys_exist_in_both_languages PASSED
tests/test_static_sweeps.py::test_every_data_act_handler_exists PASSED
tests/test_static_sweeps.py::test_silent_except_count_only_goes_down PASSED
tests/test_static_sweeps.py::test_remaining_silent_excepts_are_narrow PASSED
tests/test_static_sweeps.py::test_error_strings_are_escaped_in_innerhtml PASSED
tests/test_static_sweeps.py::test_zh_i18n_fullwidth_punctuation PASSED
tests/test_static_sweeps.py::test_zh_i18n_taiwan_terminology PASSED
tests/test_static_sweeps.py::test_zh_ui_says_guanxian_for_pipeline PASSED
tests/test_static_sweeps.py::test_no_inline_style_attributes_in_templates PASSED
tests/test_static_sweeps.py::test_no_inline_style_attributes_in_generated_html PASSED
tests/test_static_sweeps.py::test_search_button_is_disabled_without_a_time_range PASSED
tests/test_static_sweeps.py::test_search_range_is_watched_by_value_not_by_change_event PASSED
tests/test_static_sweeps.py::test_enter_runs_the_search_and_respects_the_disabled_rule PASSED
tests/test_static_sweeps.py::test_search_pane_re_renders_on_language_change PASSED
tests/test_static_sweeps.py::test_ui_strings_use_taiwan_terminology PASSED
tests/test_static_sweeps.py::test_no_css_variable_is_used_without_being_defined PASSED
tests/test_static_sweeps.py::test_theme_tokens_are_defined_for_both_themes PASSED
tests/test_static_sweeps.py::test_no_select_uses_the_browsers_own_dropdown PASSED
tests/test_static_sweeps.py::test_every_python_file_declares_its_licence PASSED
tests/test_static_sweeps.py::test_the_declared_licence_matches_pyproject_and_LICENSE PASSED
tests/test_static_sweeps.py::test_search_usage_is_shown_as_examples_not_prose PASSED
tests/test_static_sweeps.py::test_zh_docs_use_taiwanese_terminology PASSED
tests/test_static_sweeps.py::test_offline_bundle_can_do_a_first_install PASSED
tests/test_static_sweeps.py::test_report_engine_install_is_verified_not_assumed PASSED
tests/test_static_sweeps.py::test_installer_does_not_die_where_systemd_is_absent PASSED
tests/test_static_sweeps.py::test_release_scripts_capture_exit_codes_under_set_e PASSED
tests/test_static_sweeps.py::test_run_tests_fails_when_the_version_check_fails PASSED
tests/test_static_sweeps.py::test_vendored_files_match_their_manifest PASSED
tests/test_static_sweeps.py::test_a_class_with_its_own_display_still_honours_is_hidden PASSED
tests/test_static_sweeps.py::test_the_security_page_redraws_on_a_language_switch PASSED
tests/test_static_sweeps.py::test_no_page_function_is_defined_twice PASSED
tests/test_storage_ownership.py::test_fix_dir_ownership_as_root 2026-12-30T03:28:48.568275Z [warning  ] Fixing directory ownership     new_owner=jt-glogarch path=/tmp/tmp9u3bm4e9/archives/log4
PASSED
tests/test_storage_ownership.py::test_fix_dir_ownership_not_root SKIPPED
tests/test_storage_ownership.py::test_fix_only_under_base_path PASSED
tests/test_streams_cleanup.py::test_matches_stream_by_index_set_not_just_title PASSED
tests/test_streams_cleanup.py::test_does_not_touch_unrelated_streams PASSED
tests/test_streams_cleanup.py::test_title_prefix_match_still_works PASSED
tests/test_streams_cleanup.py::test_command_source_matches_by_index_set_id PASSED
tests/test_streams_cleanup.py::test_streams_are_deleted_before_index_sets PASSED
tests/test_summary_pdf_layout.py::test_an_event_timeline_is_one_drawing_per_event PASSED
tests/test_summary_pdf_layout.py::test_the_template_lets_a_page_end_between_events PASSED
tests/test_summary_pdf_layout.py::test_pieces_of_one_list_flow_in_one_card PASSED
tests/test_summary_pdf_layout.py::test_dashboards_are_drawn_near_the_pdf_width PASSED
tests/test_summary_pdf_layout.py::test_summary_sections_follow_one_another_but_dashboard_reports_keep_a_page_each PASSED
tests/test_summary_pdf_layout.py::test_a_too_wide_flowchart_can_be_drawn_the_other_way_round PASSED
tests/test_summary_pdf_layout.py::test_a_tall_drawing_is_cut_between_its_boxes PASSED
tests/test_summary_pdf_layout.py::test_a_section_title_is_kept_with_a_first_card_that_cannot_be_split PASSED
tests/test_summary_pdf_layout.py::test_a_long_table_in_a_summary_runs_on_over_the_pages PASSED
tests/test_summary_pdf_layout.py::test_the_layout_check_finds_a_title_alone_at_a_page_foot PASSED
tests/test_summary_pdf_layout.py::test_only_half_width_cards_share_a_flex_row_in_a_summary PASSED
tests/test_summary_pdf_layout.py::test_a_tall_diagram_flows_in_pieces_and_a_tall_box_stays_whole PASSED
tests/test_summary_pdf_layout.py::test_a_subgraph_frame_is_not_one_uncuttable_block PASSED
tests/test_summary_pdf_layout.py::test_the_flowchart_really_cuts_inside_a_subgraph PASSED
tests/test_summary_pdf_layout.py::test_a_comparison_table_in_a_big_card_is_one_block_not_its_cells PASSED
tests/test_summary_pdf_layout.py::test_a_long_table_is_cut_between_its_rows PASSED
tests/test_summary_pdf_layout.py::test_a_label_beside_its_value_card_stays_in_one_picture PASSED
tests/test_summary_pdf_layout.py::test_no_two_dashboard_pictures_overlap PASSED
tests/test_summary_pdf_layout.py::test_a_short_timeline_is_never_split_and_a_long_one_leaves_no_event_alone PASSED
tests/test_table_sort_whole_list.py::test_each_paged_table_names_its_whole_list_sorter_and_keys PASSED
tests/test_table_sort_whole_list.py::test_incidents_are_sorted_before_paging 2026-12-30T03:30:12.675707Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:30:12.677293Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:30:12.867412Z [warning  ] Graylog index ranges not read  error='[Errno 111] Connection refused' server=s1
PASSED
tests/test_table_sort_whole_list.py::test_audit_is_sorted_before_paging PASSED
tests/test_table_sort_whole_list.py::test_alerting_sorts_the_whole_filtered_list_in_the_browser PASSED
tests/test_table_sort_whole_list.py::test_log_lines_take_their_colour_from_their_own_level PASSED
tests/test_table_sort_whole_list.py::test_small_layout_fixes_of_2026_12_01 PASSED
tests/test_table_sort_whole_list.py::test_operations_per_day_cover_every_day_and_count_failed_logins PASSED
tests/test_table_sort_whole_list.py::test_settings_save_and_test_sit_inside_their_cards PASSED
tests/test_threat_intel.py::test_parse_feeds PASSED
tests/test_threat_intel.py::test_matcher PASSED
tests/test_threat_intel.py::test_refresh_replaces_and_a_failure_keeps_the_old_copy 2026-12-30T03:30:13.731679Z [warning  ] Threat-intel feed refresh failed error='no route' feed=feodo
2026-12-30T03:30:13.734747Z [warning  ] Threat-intel feed refresh failed error='no route' feed=tor_exit
PASSED
tests/test_threat_intel.py::test_download_refuses_an_empty_or_huge_feed PASSED
tests/test_threat_intel.py::test_a_feed_that_suddenly_shrinks_keeps_the_previous_list 2026-12-30T03:30:13.821430Z [warning  ] Threat-intel feed refresh failed error='the feed shrank from 400 to 1 entries; the previous list is kept' feed=tor_exit
PASSED
tests/test_threat_intel.py::test_a_download_has_an_overall_deadline PASSED
tests/test_threat_intel.py::test_matching_is_indexed_and_exact PASSED
tests/test_threat_intel.py::test_matcher_for_is_off_by_default_and_follows_settings PASSED
tests/test_threat_intel.py::test_risk_factor PASSED
tests/test_threat_intel.py::test_api_and_incident_marks 2026-12-30T03:30:14.743263Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:30:14.744206Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:30:14.885871Z [info     ] Audit                          action=security_ti_settings detail='enabled=True feeds=tor_exit every=168h' ip=testclient user=localadmin
2026-12-30T03:30:14.958571Z [info     ] Audit                          action=security_ti_refresh detail='feeds=tor_exit' ip=testclient user=localadmin
PASSED
tests/test_threat_intel.py::test_evidence_mentions_the_listing PASSED
tests/test_threat_intel.py::test_scheduler_job_follows_the_switch PASSED
tests/test_threat_intel.py::test_i18n_keys_exist_in_every_language PASSED
tests/test_threat_intel.py::test_the_refresh_is_scheduled_from_the_last_one_not_from_each_restart PASSED
tests/test_threat_intel.py::test_spamhaus_drop_comes_as_json_lines_for_both_address_families PASSED
tests/test_threat_intel.py::test_new_feeds_are_offered_but_not_selected_by_default PASSED
tests/test_threat_intel.py::test_a_csv_feed_gives_its_first_column PASSED
tests/test_tls_trust.py::test_pyproject_requires_a_certifi_without_the_compromised_root PASSED
tests/test_tls_trust.py::test_the_bundle_httpx_uses_does_not_trust_the_compromised_root PASSED
tests/test_tls_verify.py::test_no_call_site_hardcodes_verify_false PASSED
tests/test_tls_verify.py::test_target_matching_a_configured_server_inherits_its_setting PASSED
tests/test_tls_verify.py::test_unknown_target_keeps_the_previous_behaviour PASSED
tests/test_tls_verify.py::test_default_ports_are_normalised PASSED
tests/test_tls_verify.py::test_broken_settings_object_never_raises PASSED
tests/test_ui_138.py::test_app_audit_tiles_count_the_last_24_hours PASSED
tests/test_ui_138.py::test_app_audit_tiles_are_on_the_page PASSED
tests/test_ui_138.py::test_tables_show_loading_until_their_rows_arrive PASSED
tests/test_ui_138.py::test_date_picker_replaces_the_browsers_and_keeps_the_value_format PASSED
tests/test_ui_138.py::test_report_pictures_are_turned_light PASSED
tests/test_ui_138.py::test_findings_in_the_report_are_plain PASSED
tests/test_ui_138.py::test_the_current_page_row_is_plain_grey PASSED
tests/test_ui_138.py::test_sigma_select_all_says_what_it_left_out PASSED
tests/test_ui_138.py::test_timelines_pick_the_picture_that_fits PASSED
tests/test_ui_138.py::test_dashboard_blocks_become_cards_two_narrow_to_a_row PASSED
tests/test_ui_138.py::test_a_dark_dashboard_is_taken_apart_and_turned_light_in_a_real_browser PASSED
tests/test_ui_138.py::test_the_date_picker_sets_the_real_input_in_a_real_browser PASSED
tests/test_ui_138.py::test_an_empty_table_shows_loading_in_a_real_browser PASSED
tests/test_ui_138.py::test_every_tool_has_a_readable_name_in_all_three_languages PASSED
tests/test_ui_138.py::test_app_audit_tiles_through_the_api 2026-12-30T03:30:36.024653Z [warning  ] Audit                          action=login_failed detail='User: localadmin' ip=testclient user=-
2026-12-30T03:30:36.236002Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:30:36.237056Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
PASSED
tests/test_ui_138.py::test_from_to_rows_too_short_to_see_become_events_with_durations PASSED
tests/test_ui_138.py::test_report_blocks_are_sized_by_their_page_width PASSED
tests/test_ui_138.py::test_the_summary_look_defaults_to_the_ai_look_until_the_user_picks_another PASSED
tests/test_ui_138.py::test_summary_cover_names_the_graylog_version_and_reports_have_no_beta_badge PASSED
tests/test_ui_138.py::test_record_lists_from_the_answer_go_into_the_report_as_tables PASSED
tests/test_ui_138.py::test_mcp_graylog_record_lists_become_record_tables_too PASSED
tests/test_ui_138.py::test_the_light_theme_preview_shows_a_dark_dashboard_light_in_a_real_browser PASSED
tests/test_upgrade.py::test_old_db_without_source_column PASSED
tests/test_upgrade.py::test_old_config_without_new_fields PASSED
tests/test_upgrade.py::test_existing_archives_survive PASSED
tests/test_upgrade.py::test_db_backup_before_upgrade PASSED
tests/test_upgrade_divergence.py::test_rewritten_upstream_is_recovered_not_abandoned PASSED
tests/test_upgrade_divergence.py::test_a_plain_behind_clone_is_left_for_the_normal_pull PASSED
tests/test_upgrade_divergence.py::test_upgrade_script_still_fails_loudly_when_it_cannot_recover PASSED
tests/test_upgrade_divergence.py::test_recovery_block_is_present_in_the_shipped_script[git rev-list --count "$_upstream..HEAD"] PASSED
tests/test_upgrade_divergence.py::test_recovery_block_is_present_in_the_shipped_script[git rev-list --count "HEAD..$_upstream"] PASSED
tests/test_upgrade_divergence.py::test_recovery_block_is_present_in_the_shipped_script[git reset --hard "$_upstream"] PASSED
tests/test_upgrade_script.py::test_upgrade_script_exists PASSED
tests/test_upgrade_script.py::test_upgrade_script_content PASSED
tests/test_upgrade_script.py::test_upgrade_script_checks_root PASSED
tests/test_upgrade_script.py::test_upgrade_script_shows_version_change PASSED
tests/test_upgrade_script.py::test_readme_mentions_upgrade_script PASSED
tests/test_upgrade_script.py::test_install_script_systemd_default_yes PASSED
tests/test_upgrade_script.py::test_upgrade_script_adds_retention_days PASSED
tests/test_upgrade_script.py::test_upgrade_script_op_audit_has_retention_days PASSED
tests/test_upgrade_script.py::test_readme_git_clone_has_sudo PASSED
tests/test_upgrade_script.py::test_memory_cap_is_soft_only PASSED
tests/test_upgrade_script.py::test_db_backup_probe_runs_inside_install_dir PASSED
tests/test_websearch.py::test_off_by_default PASSED
tests/test_websearch.py::test_search_through_the_mcp_session 2026-12-30T03:30:47.331798Z [info     ] Web search                     ms=7 query_chars=14 results=2
2026-12-30T03:30:47.337965Z [info     ] Web search                     ms=1 query_chars=7 results=2
2026-12-30T03:30:47.349389Z [info     ] Web search                     ms=6 query_chars=5 results=2
PASSED
tests/test_websearch.py::test_a_reply_without_pages_is_called_empty 2026-12-30T03:30:47.362284Z [info     ] Web search                     ms=4 query_chars=3 results=0
PASSED
tests/test_websearch.py::test_internal_data_never_leaves[exploit 192.168.1.36 iis] PASSED
tests/test_websearch.py::test_internal_data_never_leaves[10.0.0.5] PASSED
tests/test_websearch.py::test_internal_data_never_leaves[fe80::1 iis] PASSED
tests/test_websearch.py::test_internal_data_never_leaves[dc1.corp.example error] PASSED
tests/test_websearch.py::test_internal_data_never_leaves[mail from jason@corp.example] PASSED
tests/test_websearch.py::test_internal_data_never_leaves[ACME Corp project x] PASSED
tests/test_websearch.py::test_general_words_may_leave[CVE-2026-142748 IIS ASP.NET] PASSED
tests/test_websearch.py::test_general_words_may_leave[8.8.8.8 abuse] PASSED
tests/test_websearch.py::test_general_words_may_leave[std::string error] PASSED
tests/test_websearch.py::test_general_words_may_leave[nvd.nist.gov CVE] PASSED
tests/test_websearch.py::test_general_words_may_leave[w3wp.exe crash 12:30:45] PASSED
tests/test_websearch.py::test_jt_ipam_subnets_count_as_internal PASSED
tests/test_websearch.py::test_offered_only_in_the_chat PASSED
tests/test_websearch.py::test_the_search_text_is_not_a_graylog_query_and_the_budget_holds 2026-12-30T03:30:47.464407Z [info     ] Web search                     ms=3 query_chars=29 results=2
2026-12-30T03:30:47.467504Z [info     ] AI tool failed                 channel=chat error='Not searched: 10.1.1.1 is an internal address. Internal addresses, host names and accounts never leave for the internet. Search with general words instead (the product, the CVE id, the error text without names).' tool=web_search
2026-12-30T03:30:47.472850Z [info     ] Web search                     ms=2 query_chars=1 results=2
2026-12-30T03:30:47.475747Z [info     ] AI tool failed                 channel=chat error='Web search limit for one question reached (2); answer with what was found, and say what could not be checked.' tool=web_search
PASSED
tests/test_websearch.py::test_the_record_keeps_titles_and_urls_only PASSED
tests/test_websearch.py::test_the_rules_are_added_only_with_the_tool PASSED
tests/test_websearch.py::test_settings_save_test_and_refuse 2026-12-30T03:30:48.076851Z [info     ] The localadmin password hash is now stored in the salted format
2026-12-30T03:30:48.077715Z [info     ] Audit                          action=login_success detail='User: localadmin (local admin)' ip=testclient user=localadmin
2026-12-30T03:30:48.143854Z [info     ] Audit                          action=web_search_test detail='url=http://mcp.test:8021/mcp server=searxng web_search=True' ip=testclient user=localadmin
2026-12-30T03:30:48.172162Z [info     ] Audit                          action=web_search_settings_saved detail='enabled=True url=http://mcp.test:8021/mcp per_question=10 ai_only=False blocked_words=2' ip=testclient user=localadmin
2026-12-30T03:30:48.266658Z [info     ] Audit                          action=web_search_settings_saved detail='enabled=False url=http://mcp.test:8021/mcp per_question=10 ai_only=False blocked_words=2' ip=testclient user=localadmin
PASSED
tests/test_websearch.py::test_one_site_does_not_fill_the_list 2026-12-30T03:30:48.285180Z [info     ] Web search                     ms=3 query_chars=15 results=3
PASSED
tests/test_zh_tw_fix.py::test_simplified_characters_and_mainland_words_are_fixed_outside_code PASSED
tests/test_zh_tw_fix.py::test_no_mapped_character_is_a_traditional_one PASSED
tests/test_zh_tw_fix.py::test_answers_and_summaries_go_through_it PASSED
tests/test_zh_tw_fix.py::test_a_dashboard_or_diagram_the_model_drew_is_fixed_but_quoted_code_is_not PASSED
tests/test_zh_tw_fix.py::test_the_streamed_answer_is_fixed_too PASSED

=============================== warnings summary ===============================
tests/test_ai.py::test_an_answer_goes_on_after_the_page_is_left
  /usr/local/lib/python3.10/dist-packages/websockets/legacy/__init__.py:6: DeprecationWarning: websockets.legacy is deprecated; see https://websockets.readthedocs.io/en/stable/howto/upgrade.html for upgrade instructions
    warnings.warn(  # deprecated in 14.0 - 2024-11-09

tests/test_ai.py::test_an_answer_goes_on_after_the_page_is_left
  /usr/local/lib/python3.10/dist-packages/uvicorn/protocols/websockets/websockets_impl.py:17: DeprecationWarning: websockets.server.WebSocketServerProtocol is deprecated
    from websockets.server import WebSocketServerProtocol

tests/test_ui_138.py::test_the_light_theme_preview_shows_a_dark_dashboard_light_in_a_real_browser
tests/test_ui_138.py::test_the_light_theme_preview_shows_a_dark_dashboard_light_in_a_real_browser
  /opt/jt-glogarch/tests/test_ui_138.py:372: DeprecationWarning: Image.Image.getdata is deprecated and will be removed in Pillow 14 (2027-10-15). Use get_flattened_data instead.
    lum = lambda png: sum(Image.open(io.BytesIO(png)).convert("L").getdata()) / 16

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
=========== 3547 passed, 1 skipped, 4 warnings in 1016.74s (0:16:56) ===========
```

## Version Check

```
Canonical version: 1.64.0
OK: version '1.64.0' has exactly one source of truth.
```
