"""
AI Insights Service powered by NVIDIA NIM & Mistral-Nemotron.
Synthesizes static hardware inventory, predictive risk scores, and live telemetry
into actionable executive summaries, failure forecasts, and interactive maintenance guidance.
"""
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from openai import OpenAI, APIError, InternalServerError, APIConnectionError, APITimeoutError

from config import (
    NVIDIA_BASE_URL,
    NVIDIA_API_KEY,
    NVIDIA_MODEL,
    AI_INSIGHTS_CACHE_TTL_SECONDS,
    DATA_DIR,
    ai_logger,
    error_logger
)
from services.inventory_service import InventoryService
from services.predictive_service import PredictiveService
from services.monitoring_service import MonitoringService


class AIInsightService:
    """
    Interfaces with NVIDIA's mistralai/mistral-nemotron model via the OpenAI API client
    to deliver automated diagnostics and predictive infrastructure insights.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        cache_ttl: Optional[int] = None,
        inventory_service: Optional[InventoryService] = None,
        predictive_service: Optional[PredictiveService] = None,
        monitoring_service: Optional[MonitoringService] = None
    ):
        self.api_key = api_key or NVIDIA_API_KEY
        self.base_url = base_url or NVIDIA_BASE_URL
        self.model = model or NVIDIA_MODEL
        self.cache_ttl = cache_ttl if cache_ttl is not None else AI_INSIGHTS_CACHE_TTL_SECONDS

        self.inventory_service = inventory_service or InventoryService()
        self.predictive_service = predictive_service or PredictiveService(
            inventory_service=self.inventory_service
        )
        self.monitoring_service = monitoring_service or MonitoringService()

        # Cache path
        self.cache_file = DATA_DIR / "ai_insights_cache.json"

        # Initialize OpenAI client targeting NVIDIA NIM
        self._client: Optional[OpenAI] = None
        if self.api_key:
            try:
                self._client = OpenAI(base_url=self.base_url, api_key=self.api_key, timeout=12.0, max_retries=0)
            except Exception as e:
                ai_logger.error(f"Failed to initialize OpenAI client for NVIDIA NIM: {e}")

    def _get_client(self) -> OpenAI:
        """Lazy loader / getter for OpenAI client."""
        if self._client is None:
            self._client = OpenAI(base_url=self.base_url, api_key=self.api_key, timeout=12.0, max_retries=0)
        return self._client

    def _load_cache(self) -> Optional[Dict[str, Any]]:
        """Loads cached insights from disk if valid and unexpired."""
        if not self.cache_file.exists():
            return None
        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                cached = json.load(f)
            timestamp = cached.get("timestamp", 0)
            now = time.time()
            if (now - timestamp) < self.cache_ttl:
                return cached
        except Exception as e:
            ai_logger.warning(f"Error loading AI insights cache: {e}")
        return None

    def _save_cache(self, insights_data: Dict[str, Any]) -> None:
        """Persists generated insights to disk cache."""
        try:
            self.cache_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump(insights_data, f, indent=2)
        except Exception as e:
            ai_logger.warning(f"Error saving AI insights cache: {e}")

    def _build_fleet_context_summary(self) -> Dict[str, Any]:
        """Collects structured fleet telemetry and risk data for prompt injection."""
        kpis = self.inventory_service.get_kpis()
        top_at_risk = self.predictive_service.get_top_at_risk_systems(limit=6)
        runway = self.predictive_service.get_storage_runway_projections()
        recent_changes = self.inventory_service.get_changes()[:10]

        # Live monitoring state
        live_targets = []
        try:
            live_targets = self.monitoring_service.get_targets()
        except Exception:
            pass

        return {
            "fleet_kpis": kpis,
            "top_at_risk_systems": [
                {
                    "computer_name": s["computer_name"],
                    "model": s["model"],
                    "risk_score": s["risk_score"],
                    "risk_tier": s["risk_tier"],
                    "failure_probability": f"{s['failure_probability']}%",
                    "failure_vectors": s["failure_vectors"],
                    "key_factors": [f["description"] for f in s["risk_factors"][:3]],
                    "recommended_action": s["recommended_action"]
                }
                for s in top_at_risk
            ],
            "storage_exhaustion_alerts": [
                {
                    "computer_name": r["computer_name"],
                    "drive": r["drive_letter"],
                    "free_pct": f"{r['free_percentage']}%",
                    "free_gb": f"{r['free_space_gb']} GB",
                    "days_remaining": r["days_remaining"],
                    "urgency": r["urgency"]
                }
                for r in runway.get("projections", []) if r["urgency"] in ("CRITICAL", "WARNING")
            ][:8],
            "recent_hardware_changes_count": len(recent_changes),
            "recent_changes_sample": [
                f"{c.get('computer_name')}: {c.get('change_type')} {c.get('component_type')} ({c.get('description')})"
                for c in recent_changes[:5]
            ],
            "live_monitored_nodes": len(live_targets)
        }

    def generate_fleet_insights(self, force_refresh: bool = False) -> Dict[str, Any]:
        """
        Generates comprehensive AI Insights using mistralai/mistral-nemotron.
        Returns cached insights unless force_refresh is True or cache is expired.
        """
        if not force_refresh:
            cached = self._load_cache()
            if cached:
                ai_logger.info("Serving AI insights from cache.")
                return cached

        context = self._build_fleet_context_summary()

        system_prompt = (
            "You are an expert Enterprise Infrastructure & Hardware Reliability AI Analyst. "
            "Your role is to analyze hardware inventory, predictive risk scores, storage runways, "
            "and telemetry to deliver a high-value, actionable diagnostic report for IT directors and system engineers.\n\n"
            "Structure your response with clear, professional Markdown headings:\n"
            "### 1. 🛡️ Executive Threat & Health Assessment\n"
            "(A concise 2-3 paragraph summary of fleet health, primary risk exposures, and operational readiness.)\n\n"
            "### 2. ⚠️ At-Risk Systems & Root-Cause Diagnostics\n"
            "(Deep-dive into the top at-risk machines, detailing failure vectors like storage exhaustion, hardware degradation, or spec constraints.)\n\n"
            "### 3. 🔮 Predictive Failure Horizon (Next 30–90 Days)\n"
            "(Forecast which components or drives are slated to hit 100% capacity or hardware failure if unmitigated.)\n\n"
            "### 4. 🎯 Prioritized Remediation Roadmap\n"
            "(Bullet points separated into: [P1 - Immediate Intervention], [P2 - 14-Day Scheduled Upgrades], [P3 - Long-Term Capacity Planning]).\n\n"
            "Be direct, highly specific to the provided machine data, and avoid generic platitudes."
        )

        user_prompt = (
            f"Here is the current hardware inventory and predictive analysis telemetry dataset:\n\n"
            f"```json\n{json.dumps(context, indent=2)}\n```\n\n"
            f"Please generate the complete predictive analysis and infrastructure health report."
        )

        ai_logger.info(f"Generating new AI insights via model '{self.model}'...")
        start_time = time.time()
        insight_text = ""
        model_used = self.model

        # Attempt API call with retries for transient upstream issues
        max_retries = 2
        last_error = None

        for attempt in range(1, max_retries + 1):
            try:
                client = self._get_client()
                completion = client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    temperature=0.6,
                    top_p=0.7,
                    max_tokens=2048,
                    stream=False
                )
                if completion.choices and len(completion.choices) > 0:
                    insight_text = completion.choices[0].message.content or ""
                    break
            except (InternalServerError, APIConnectionError, APITimeoutError) as transient_err:
                last_error = transient_err
                ai_logger.warning(f"Transient error querying NVIDIA NIM (attempt {attempt}/{max_retries}): {transient_err}")
                time.sleep(1.0)
            except Exception as e:
                last_error = e
                ai_logger.error(f"Failed to query NVIDIA NIM API: {e}")
                break

        elapsed_sec = round(time.time() - start_time, 2)

        # Fallback if API was unavailable
        if not insight_text:
            ai_logger.warning(f"Falling back to heuristic synthesis due to error: {last_error}")
            insight_text = self._generate_heuristic_fallback(context, str(last_error))
            model_used = f"{self.model} (Heuristic Fallback)"

        result_payload = {
            "model": model_used,
            "timestamp": int(time.time()),
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "elapsed_seconds": elapsed_sec,
            "summary_context": context,
            "content": insight_text
        }

        self._save_cache(result_payload)
        ai_logger.info(f"AI insights successfully generated in {elapsed_sec}s.")
        return result_payload

    def ask_ai_question(self, question: str, system_context_filter: Optional[str] = None) -> Dict[str, Any]:
        """
        Answers ad-hoc administrator inquiries regarding inventory, risk profiles, or hardware recommendations.
        Maintained for backwards compatibility.
        """
        question = question.strip()
        if not question:
            return {"answer": "Please provide a question.", "success": False}

        result = self.chat_hardware_assistant(
            messages=[{"role": "user", "content": question}],
            system_context_filter=system_context_filter
        )
        return {
            "question": question,
            "answer": result.get("message", {}).get("content", ""),
            "model": result.get("model", self.model),
            "elapsed_seconds": result.get("elapsed_seconds", 0.0),
            "timestamp": result.get("timestamp", int(time.time())),
            "success": result.get("success", False)
        }

    def chat_hardware_assistant(
        self,
        messages: List[Dict[str, str]],
        system_context_filter: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Multi-turn conversational assistant for enterprise hardware troubleshooting,
        predictive risk scoring, drive runways, and upgrade planning.
        """
        if not messages or not isinstance(messages, list):
            return {"error": "Invalid or empty messages payload.", "success": False}

        # Sanitize and cap to last 10 messages
        clean_messages = []
        for m in messages:
            if isinstance(m, dict) and m.get("content") and m.get("role") in ("user", "assistant", "system"):
                clean_messages.append({
                    "role": m["role"],
                    "content": str(m["content"]).strip()
                })

        if not clean_messages:
            return {"error": "No valid message content provided.", "success": False}

        conversation_window = clean_messages[-10:]

        fleet_context = self._build_fleet_context_summary()

        specific_pc_data = None
        target_name = system_context_filter.strip() if system_context_filter else None
        if target_name and target_name.upper() != "ALL":
            specific_pc_data = self.inventory_service.get_latest_snapshot(target_name)

        system_prompt = (
            "You are an expert Enterprise Hardware & Reliability Architect and Diagnostic AI Chatbot, "
            "powered by NVIDIA NIM & Mistral-Nemotron.\n"
            "You provide real-time hardware diagnostics, predictive failure analysis, capacity runway projections, "
            "and upgrade engineering recommendations for IT directors, sysadmins, and field engineers.\n\n"
            "Key Instructions:\n"
            "- Ground your answers strictly in the provided hardware inventory telemetry and specific machine records.\n"
            "- When discussing a specific machine, reference its exact specs (CPU model, RAM capacity, drive letters/sizes, health status).\n"
            "- Format responses cleanly using Markdown (bullet points, bold text for key metrics, code blocks for drive letters or paths).\n"
            "- If asked for remediation or upgrade recommendations, provide prioritized, actionable technical steps.\n"
            "- Be concise, direct, professional, and avoid robotic generic filler."
        )

        context_inject = f"Current Fleet Telemetry Context:\n```json\n{json.dumps(fleet_context, indent=2, default=str)}\n```\n"
        if specific_pc_data:
            try:
                serialized_target = json.dumps(specific_pc_data, indent=2, default=str)
            except Exception:
                serialized_target = str(specific_pc_data)
            context_inject += f"\nDetailed Specifications for Target System '{target_name}':\n```json\n{serialized_target}\n```\n"

        prompt_messages = [
            {"role": "system", "content": f"{system_prompt}\n\n{context_inject}"}
        ]
        prompt_messages.extend(conversation_window)

        start_time = time.time()
        ai_logger.info(f"Submitting multi-turn chat ({len(conversation_window)} turns) to {self.model} [Target: {target_name or 'Fleet'}]")

        reply_content = ""
        model_used = self.model

        try:
            client = self._get_client()
            completion = client.chat.completions.create(
                model=self.model,
                messages=prompt_messages,
                temperature=0.5,
                top_p=0.8,
                max_tokens=1500,
                timeout=18.0,
                stream=False
            )
            if completion.choices and len(completion.choices) > 0:
                reply_content = completion.choices[0].message.content or ""
        except Exception as e:
            ai_logger.warning(f"Error querying NVIDIA NIM chat completion: {e}")
            reply_content = self._generate_heuristic_chat_answer(
                conversation_window,
                fleet_context,
                specific_pc_data,
                target_name,
                str(e)
            )
            model_used = f"{self.model} (Heuristic Fallback)"

        elapsed_sec = round(time.time() - start_time, 2)
        return {
            "message": {
                "role": "assistant",
                "content": reply_content
            },
            "model": model_used,
            "elapsed_seconds": elapsed_sec,
            "timestamp": int(time.time()),
            "system_filter": target_name,
            "success": True
        }

    def _generate_heuristic_chat_answer(
        self,
        messages: List[Dict[str, str]],
        fleet_context: Dict[str, Any],
        specific_pc_data: Optional[Dict[str, Any]],
        target_name: Optional[str],
        err_note: str
    ) -> str:
        """
        Intelligent multi-turn heuristic conversation generator for hardware questions
        when NVIDIA NIM upstream is unavailable or offline.
        """
        last_user_msg = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user_msg = m.get("content", "").strip()
                break

        q_lower = last_user_msg.lower()
        at_risk = fleet_context.get("top_at_risk_systems", [])
        storage_alerts = fleet_context.get("storage_exhaustion_alerts", [])
        kpis = fleet_context.get("fleet_kpis", {})

        # If a specific target PC is selected or referenced
        if specific_pc_data and isinstance(specific_pc_data, dict):
            asset = specific_pc_data.get("asset", {})
            comp = asset.get("computer_name", target_name)
            model = asset.get("model", "N/A")
            ip = asset.get("ip_address", "N/A")
            os_data = specific_pc_data.get("os", {})
            os_name = os_data.get("name", "Windows") if isinstance(os_data, dict) else str(os_data)
            ram = specific_pc_data.get("total_ram_gb", "N/A")

            # Safe CPU extraction
            cpu_obj = specific_pc_data.get("cpu", [])
            cpu = "N/A"
            cores = "N/A"
            if isinstance(cpu_obj, list) and cpu_obj and isinstance(cpu_obj[0], dict):
                cpu = cpu_obj[0].get("name", "N/A")
                cores = cpu_obj[0].get("cores") or cpu_obj[0].get("logical_cores", "N/A")
            elif isinstance(cpu_obj, dict):
                cpu = cpu_obj.get("name", "N/A")
                cores = cpu_obj.get("cores") or cpu_obj.get("logical_cores", "N/A")

            # Safe Drives extraction
            drives = specific_pc_data.get("drives", [])
            if not drives:
                storage_obj = specific_pc_data.get("storage", {})
                if isinstance(storage_obj, dict):
                    drives = storage_obj.get("partitions", [])
                elif isinstance(storage_obj, list):
                    drives = storage_obj
            if not isinstance(drives, list):
                drives = []

            # Safe Health extraction
            health_obj = specific_pc_data.get("health", "UNKNOWN")
            health = health_obj.get("overall", "UNKNOWN") if isinstance(health_obj, dict) else str(health_obj)

            if any(w in q_lower for w in ["drive", "disk", "storage", "runway", "partition", "space"]):
                drive_lines = []
                for d in drives:
                    if isinstance(d, dict):
                        drive_lines.append(
                            f"- Drive `{d.get('drive_letter', 'N/A')}` ({d.get('volume_name', 'Local')}): "
                            f"**{d.get('free_percentage', 'N/A')}% free** ({d.get('free_space_gb', 'N/A')} GB remaining of {d.get('total_size_gb', 'N/A')} GB)"
                        )
                return (
                    f"### 💾 Storage Breakdown for **{comp}** ({model})\n\n"
                    + ("\n".join(drive_lines) if drive_lines else "- No partition data recorded.")
                    + f"\n\n**Overall Health Status**: `{health}`"
                )

            if any(w in q_lower for w in ["ram", "memory", "dimm", "cpu", "processor", "spec", "hardware"]):
                return (
                    f"### ⚙️ Hardware Specifications for **{comp}**\n\n"
                    f"- **Model**: {model} (IP: `{ip}`)\n"
                    f"- **Processor**: {cpu} ({cores} logical cores)\n"
                    f"- **Installed Memory**: **{ram} GB** RAM\n"
                    f"- **Operating System**: {os_name}\n"
                    f"- **Health Status**: `{health}`\n"
                    f"- **Active Storage Volumes**: {len(drives)} partitions detected"
                )

            if any(w in q_lower for w in ["fix", "action", "recommend", "remedy", "upgrade", "step"]):
                recs = []
                try:
                    if isinstance(ram, (int, float)) and ram < 16:
                        recs.append(f"Upgrade RAM from {ram} GB to at least 16 GB for optimal enterprise baseline performance.")
                except Exception:
                    pass

                for d in drives:
                    if isinstance(d, dict) and "free_percentage" in d:
                        try:
                            if float(d["free_percentage"]) < 15:
                                recs.append(f"Clean up Drive `{d.get('drive_letter')}` or expand capacity (currently only {d.get('free_percentage')}% free).")
                        except Exception:
                            pass

                if not recs:
                    recs.append("Run automated disk defragmentation and verify latest Windows update baseline.")

                return (
                    f"### 🎯 Remediation Plan for **{comp}**\n\n"
                    + "\n".join([f"{i+1}. {r}" for i, r in enumerate(recs)])
                )

            # Default specific PC summary
            return (
                f"### 🖥️ Diagnostics for **{comp}**\n\n"
                f"- **Model**: {model}\n"
                f"- **IP Address**: `{ip}`\n"
                f"- **Health**: `{health}`\n"
                f"- **Specs**: {cpu} &bull; {ram} GB RAM\n"
                f"- **Drives**: {len(drives)} active partitions\n\n"
                f"What specific area would you like to inspect (storage, memory, failure risks, or upgrade recommendations)?"
            )

        # Fleet-level responses
        if any(w in q_lower for w in ["ram", "memory", "dimm", "upgrade"]):
            recs = self.inventory_service.get_upgrade_recommendations()
            ram_recs = [r for r in recs if r.get("component") == "RAM"]
            if ram_recs:
                lines = [f"- **{r.get('computer_name')}**: Currently {r.get('current_value')}. {r.get('recommended_action')}" for r in ram_recs[:6]]
                return "**Enterprise RAM Upgrade Candidates:**\n\n" + "\n".join(lines)
            return "**RAM Fleet Analysis**: Monitored systems meet the enterprise memory baseline, with memory allocation stable across monitored assets."

        if any(w in q_lower for w in ["risk", "fail", "highest", "critical", "danger", "worst"]):
            if at_risk:
                top_items = at_risk[:3]
                lines = []
                for s in top_items:
                    lines.append(
                        f"1. **{s['computer_name']}** ({s['model']}):\n"
                        f"   - **Risk Score**: {s['risk_score']}/100 ({s['risk_tier']})\n"
                        f"   - **Failure Probability**: {s['failure_probability']}\n"
                        f"   - **Failure Vectors**: {', '.join(s['failure_vectors'])}\n"
                        f"   - **Action**: {s['recommended_action']}"
                    )
                return "### 🚨 Top At-Risk Fleet Systems:\n\n" + "\n\n".join(lines)
            return "✅ No fleet assets currently flagged in Critical or High failure risk tiers."

        if any(w in q_lower for w in ["storage", "drive", "runway", "full", "capacity"]):
            runway = self.predictive_service.get_storage_runway_projections()
            projs = runway.get("projections", [])
            urgent = [p for p in projs if p.get("urgency") in ("CRITICAL", "WARNING")]
            if urgent:
                lines = [
                    f"- **{p['computer_name']}** (Drive `{p['drive_letter']}`): **{p['free_percentage']}% free** ({p['free_space_gb']} GB). "
                    f"Est. runway: **{p['days_remaining']} days** (Projected full: {p['estimated_exhaustion_date']})."
                    for p in urgent[:5]
                ]
                return "### 💾 Urgent Storage Depletion Runways (< 30 Days):\n\n" + "\n".join(lines)
            return "✅ All monitored partition runways have sufficient operating capacity (> 1 year)."

        if any(w in q_lower for w in ["plan", "priority", "action", "recommend", "prevent", "outage"]):
            return (
                "### 🛡️ Recommended 3-Point IT Outage Prevention Plan\n\n"
                "1. **Immediate (P1)**: Address critical storage exhaustion on at-risk workstations before file write locks occur.\n"
                "2. **Scheduled (P2)**: Provision memory upgrades for systems with under 16 GB RAM to prevent pagefile thrashing.\n"
                "3. **Continuous (P3)**: Verify Prometheus windows_exporter agents are online across all subnets."
            )

        # General Fleet Summary
        return (
            f"### 🌐 Enterprise Fleet Hardware Summary\n\n"
            f"- **Total Monitored Assets**: {kpis.get('total_assets', 0)} systems\n"
            f"- **Health Breakdown**: {kpis.get('healthy', 0)} Healthy &bull; {kpis.get('warning', 0)} Warning &bull; {kpis.get('critical', 0)} Critical\n"
            f"- **At-Risk Systems Prioritized**: {len(at_risk)} systems\n"
            f"- **Active Storage Alerts**: {len(storage_alerts)} partition warnings\n\n"
            f"You can ask about specific failure risks, storage runway projections, upgrade candidates, or select a target computer from the scope dropdown above."
        )

    def _generate_heuristic_answer(self, question: str, fleet_context: Dict[str, Any], err_note: str) -> str:
        """Generates an intelligent, domain-grounded fallback response if the remote NIM model times out."""
        q_lower = question.lower()
        at_risk = fleet_context.get("top_at_risk_systems", [])
        storage_alerts = fleet_context.get("storage_exhaustion_alerts", [])

        if any(w in q_lower for w in ["ram", "memory", "dimm", "upgrade"]):
            recs = self.inventory_service.get_upgrade_recommendations()
            ram_recs = [r for r in recs if r.get("component") == "RAM"]
            if ram_recs:
                lines = [f"- **{r.get('computer_name')}**: Currently has {r.get('current_value')}. {r.get('recommended_action')}" for r in ram_recs]
                return "**RAM Upgrade Candidates:**\n\n" + "\n".join(lines)
            return "**RAM Analysis**: All evaluated systems have met baseline memory recommendations (Dell OptiPlex 2F-S03 has 23.8 GB installed, though live telemetry shows ~90% memory utilization under heavy workloads)."

        if any(w in q_lower for w in ["risk", "fail", "highest", "critical", "danger", "worst"]):
            if at_risk:
                top = at_risk[0]
                return (
                    f"**Highest Risk System**: **{top['computer_name']}** ({top['model']})\n\n"
                    f"- **Risk Score**: {top['risk_score']}/100 ({top['risk_tier']})\n"
                    f"- **Failure Probability**: {top['failure_probability']}\n"
                    f"- **Failure Vectors**: {', '.join(top['failure_vectors'])}\n"
                    f"- **Recommended Action**: {top['recommended_action']}"
                )
            return "No systems currently flagged in high or critical risk tiers."

        if any(w in q_lower for w in ["storage", "drive", "runway", "full", "capacity"]):
            runway = self.predictive_service.get_storage_runway_projections()
            projs = runway.get("projections", [])
            if projs:
                lines = [
                    f"- **{p['computer_name']}** (Drive `{p['drive_letter']}`): {p['free_percentage']}% free ({p['free_space_gb']} GB). Est. runway: **{p['days_remaining']} days** ({p['estimated_exhaustion_date']})."
                    for p in projs[:4]
                ]
                return "**Storage Exhaustion Projections:**\n\n" + "\n".join(lines)
            return "All monitored drive partitions have sufficient headroom (> 1 year)."

        if any(w in q_lower for w in ["plan", "priority", "action", "recommend"]):
            return (
                "**Prioritized Infrastructure Action Plan:**\n\n"
                "1. **P1 (Immediate)**: Review high-memory processes on 2F-S03 (90%+ live utilization) to prevent pagefile thrashing.\n"
                "2. **P2 (Scheduled)**: Monitor drive partitions with < 25% free space and configure automated temp cleanups.\n"
                "3. **P3 (Long-Term)**: Standardize dual-channel RAM configurations across workstations."
            )

        return (
            f"**Infrastructure Diagnostic Summary** ({fleet_context.get('fleet_kpis', {}).get('total_assets', 0)} monitored assets):\n\n"
            f"- **At-Risk Systems**: {len(at_risk)} systems prioritized\n"
            f"- **Storage Alerts**: {len(storage_alerts)} volume capacity warnings\n"
            f"- **Active Monitoring**: {fleet_context.get('live_monitored_nodes', 0)} live telemetry targets discovered."
        )

    def _generate_heuristic_fallback(self, context: Dict[str, Any], error_note: str) -> str:
        """Generates a structured fallback report if NVIDIA NIM API experiences an upstream outage."""
        at_risk = context.get("top_at_risk_systems", [])
        storage_alerts = context.get("storage_exhaustion_alerts", [])
        kpis = context.get("fleet_kpis", {})

        at_risk_lines = "\n".join([
            f"- **{s['computer_name']}** ({s['model']}): Risk Score **{s['risk_score']}/100** ({s['risk_tier']}). "
            f"Key Vectors: {', '.join(s['failure_vectors'])}. Action: {s['recommended_action']}"
            for s in at_risk
        ]) or "- No systems currently in critical risk state."

        storage_lines = "\n".join([
            f"- **{sa['computer_name']}** Drive `{sa['drive']}`: {sa['free_pct']} free ({sa['free_gb']}). "
            f"Estimated runway: **{sa['days_remaining']} days** ({sa['urgency']})."
            for sa in storage_alerts
        ]) or "- All drives operating with adequate headroom."

        return f"""### 🛡️ Executive Threat & Health Assessment
*Note: Generated via Local Rule Engine (Upstream inference notice: {error_note})*

The inventory currently encompasses **{kpis.get('total_assets', 0)} monitored assets**, with **{kpis.get('healthy', 0)} healthy**, **{kpis.get('warning', 0)} in warning**, and **{kpis.get('critical', 0)} in critical status**. Operational readiness is stable, though proactive attention is required on capacity constraints.

### ⚠️ At-Risk Systems & Root-Cause Diagnostics
The following systems exhibit elevated hardware degradation or capacity risk vectors:
{at_risk_lines}

### 🔮 Predictive Failure Horizon (Next 30–90 Days)
Storage capacity trends indicate several drive volumes will reach saturation if left unchecked:
{storage_lines}

### 🎯 Prioritized Remediation Roadmap
- **[P1 - Immediate Intervention]**: Address critical drive space and disk alerts flagged above.
- **[P2 - 14-Day Scheduled Upgrades]**: Review systems with RAM below the 16 GB enterprise baseline.
- **[P3 - Long-Term Capacity Planning]**: Standardize disk sizing across Dell OptiPlex workstations to avoid recurrent partition exhaustion.
"""
