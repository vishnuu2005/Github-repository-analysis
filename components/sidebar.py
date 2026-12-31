"""Sidebar controls, token verification, and rate-limit display for RepoPulse."""

from __future__ import annotations

import streamlit as st

from services.analytics_orchestrator import get_auth_and_rate_status, run_full_analysis
from services.github_api import AuthenticationError, GitHubAPIError, RateLimitError, UserNotFoundError
from utils.config import get_config
from utils.validators import validate_date_range, validate_github_username


def _get_active_token() -> str | None:
    session_tok = st.session_state.get("session_token")
    if session_tok and str(session_tok).strip():
        return str(session_tok).strip()
    return get_config().get_env_token()


def render_sidebar() -> None:
    """Render the collapsible sidebar with account input, filters, and API rate limit status."""
    with st.sidebar:
        st.markdown("## RepoPulse")
        st.caption("GitHub Repository & Developer Analytics")

        default_user = st.session_state.get("target_username", "vishnuu2005")
        username_input = st.text_input(
            "GitHub Username",
            value=default_user,
            placeholder="e.g. vishnuu2005",
            help="Enter any public GitHub username (or your own if authenticated via GITHUB_TOKEN).",
        )

        with st.expander("Analysis Scope & Filters", expanded=False):
            include_forks = st.checkbox(
                "Include forked repositories",
                value=st.session_state.get("include_forks", True),
            )
            max_repos = st.slider(
                "Max repositories to analyze",
                min_value=5,
                max_value=50,
                value=st.session_state.get("max_repos", 15),
                step=5,
            )
            max_pages = st.slider(
                "Pagination depth (pages/repo, 100 items/page)",
                min_value=1,
                max_value=10,
                value=st.session_state.get("max_pages", 2),
            )
            include_deep = st.checkbox(
                "Deep-analyze commits, PRs & health",
                value=st.session_state.get("include_deep_details", True),
                help="Uncheck for ultra-fast profile & language overview (lazy loading).",
            )
            use_date_filter = st.checkbox("Filter commits by date range", value=False)
            start_date = None
            end_date = None
            if use_date_filter:
                c1, c2 = st.columns(2)
                start_date = c1.date_input("Start date")
                end_date = c2.date_input("End date")
            use_cache = st.checkbox("Use SQLite cache", value=True)

        analyze_clicked = st.button("Analyze Account", type="primary", width="stretch")

        active_token = _get_active_token()

        # Verify authentication once per token change (prevents extra API calls on Streamlit reruns)
        token_fp = f"auth_{bool(active_token)}_{hash(active_token) if active_token else 0}"
        if st.session_state.get("auth_status_fp") != token_fp:
            try:
                auth_status = get_auth_and_rate_status(active_token)
                st.session_state["auth_status"] = auth_status
                st.session_state["auth_status_fp"] = token_fp
                st.session_state["auth_error"] = None
            except AuthenticationError as exc:
                st.session_state["auth_status"] = {"authenticated": False, "login": None, "rate_limit": {}}
                st.session_state["auth_status_fp"] = token_fp
                st.session_state["auth_error"] = str(exc)
            except RateLimitError as exc:
                st.session_state["auth_error"] = str(exc)
            except GitHubAPIError as exc:
                st.session_state["auth_error"] = str(exc)

        if analyze_clicked:
            valid_u, msg_u = validate_github_username(username_input)
            valid_d, msg_d = validate_date_range(start_date, end_date)
            if not valid_u:
                st.error(msg_u)
            elif not valid_d:
                st.error(msg_d)
            else:
                st.session_state["target_username"] = msg_u
                st.session_state["include_forks"] = include_forks
                st.session_state["max_repos"] = max_repos
                st.session_state["max_pages"] = max_pages
                st.session_state["include_deep_details"] = include_deep
                with st.spinner(f"Analyzing @{msg_u} via GitHub API..."):
                    try:
                        bundle = run_full_analysis(
                            username=msg_u,
                            token=active_token,
                            include_forks=include_forks,
                            max_repos=max_repos,
                            max_pages_per_repo=max_pages,
                            start_date=start_date,
                            end_date=end_date,
                            include_deep_details=include_deep,
                            use_cache=use_cache,
                        )
                        st.session_state["analysis_bundle"] = bundle
                        st.session_state["auth_status"] = {
                            "authenticated": bundle.get("is_authenticated", False),
                            "login": bundle.get("authenticated_login"),
                            "rate_limit": bundle.get("rate_limit", {}),
                        }
                        st.success(f"Loaded @{bundle['username']} ({len(bundle['analyzed_repos'])} repos)")
                    except AuthenticationError as exc:
                        st.error(str(exc))
                    except UserNotFoundError as exc:
                        st.error(str(exc))
                    except RateLimitError as exc:
                        st.error(str(exc))
                    except GitHubAPIError as exc:
                        st.error(f"GitHub API error: {exc}")
                    except Exception as exc:
                        st.error(f"Unexpected error during analysis: {exc}")

        st.divider()
        auth_err = st.session_state.get("auth_error")
        if auth_err:
            st.error(auth_err)

        auth_status = st.session_state.get("auth_status") or {}
        bundle = st.session_state.get("analysis_bundle")
        rl = (bundle.get("rate_limit") if bundle else None) or auth_status.get("rate_limit") or {}

        if auth_status.get("authenticated") and auth_status.get("login"):
            st.caption(f"API Mode: **Authenticated (@{auth_status['login']})**")
        elif active_token:
            st.caption("API Mode: **Token configured (unverified)**")
        else:
            st.caption("API Mode: **Unauthenticated (60 req/hr)**")

        core = rl.get("core") or {}
        search = rl.get("search") or {}
        graphql = rl.get("graphql") or {}

        if core.get("limit") is not None:
            rem = core.get("remaining", 0)
            lim = core.get("limit", 60)
            pct = (rem / max(lim, 1)) * 100.0
            st.progress(min(max(rem / max(lim, 1), 0.0), 1.0))
            st.caption(f"Core: **{rem:,} / {lim:,}** remaining ({pct:.0f}%)")
            if pct < 15.0:
                st.warning("GitHub Core API quota is below 15%. Relying on SQLite cache is recommended.")
            if core.get("reset_iso"):
                st.caption(f"Core resets: {core['reset_iso']}")
        api_stats = (bundle or {}).get("api_stats") or {}
        if api_stats:
            st.caption(
                f"Session calls: **{api_stats.get('api_requests_made', 0)}** | "
                f"Cache hits: **{api_stats.get('cache_hits', 0)}**"
            )
        if search.get("limit") is not None:
            st.caption(f"Search: **{search.get('remaining', 0)} / {search.get('limit')}** remaining")
        if graphql.get("limit") is not None:
            st.caption(f"GraphQL: **{graphql.get('remaining', 0):,} / {graphql.get('limit'):,}** remaining")
