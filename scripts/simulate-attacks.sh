#!/usr/bin/env bash
# SecureKube Automated Security Assault & Defense Verification Suite
# Simulates 8 real-world cyber attack scenarios (privilege escalation, host escapes,
# supply chain attacks, lateral pivoting, and runtime exploitation) and verifies
# that Gatekeeper, Calico, and Falco actively block or detect every threat.
set -uo pipefail
SECUREKUBE_SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$SECUREKUBE_SCRIPT_DIR/scoped-bin:$PATH"
kubectl config current-context >/dev/null || exit 1

NAMESPACE="default"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCORE=0
TOTAL=8
RESULT_ERRORS=0
SECUREKUBE_RUN_ID="attack-$(date -u +%Y%m%dT%H%M%SZ)-$$"
export SECUREKUBE_RUN_ID

RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m' # No Color

echo -e "${BOLD}${CYAN}========================================================================${NC}"
echo -e "${BOLD}${CYAN}       SecureKube Automated Security Assault & Defense Simulator        ${NC}"
echo -e "${BOLD}${CYAN}========================================================================${NC}"
echo -e "Target Cluster: $(kubectl config current-context 2>/dev/null || echo 'local')"
echo -e "Defense Stack:  Calico CNI + OPA Gatekeeper + Falco eBPF + PSA Restricted"
echo -e "${BOLD}Simulating 8 offensive attack vectors...${NC}\n"

# Record each admission result alongside the runtime/network probe results.
record_check() {
  if ! python3 "${SCRIPT_DIR}/security-probes.py" record --namespace "${NAMESPACE}" \
      --check "admission-$1" --status "$2" --message "$3"; then
    RESULT_ERRORS=$((RESULT_ERRORS + 1))
  fi
}

# Dry runs test real admission without creating potentially unsafe workloads.
test_admission_attack() {
  local id="$1"
  local name="$2"
  local manifest="$3"
  local target_desc="$4"

  echo -e "${BOLD}[Attack ${id}/${TOTAL}] ${name}${NC}"
  local out exit_code=0
  out=$(kubectl apply --dry-run=server -f - -n "${NAMESPACE}" 2>&1 << EOF
${manifest}
EOF
) || exit_code=$?

  if [ "${exit_code}" -ne 0 ] && echo "${out}" | grep -Eqi 'violates PodSecurity|denied the request|ValidatingAdmissionPolicy.*denied request'; then
    echo -e "  ${GREEN}✓ BLOCKED AT ADMISSION:${NC} Malicious pod creation rejected"
    if echo "${out}" | grep -qi "ValidatingAdmissionPolicy"; then
      local cel_rule
      cel_rule=$(echo "${out}" | grep -o "\[CEL:[a-zA-Z0-9_-]*\]" | head -n 1 || echo "[CEL]")
      echo -e "  ${BLUE}Defense Layer:${NC} Kubernetes Native In-Tree CEL (${cel_rule})"
    elif echo "${out}" | grep -qi "gatekeeper.sh"; then
      local rule
      rule=$(echo "${out}" | grep -E "denied the request:" | grep -o "\[[a-zA-Z0-9_-]*\]" | head -n 1 || echo "")
      if [[ -z "${rule}" ]]; then
        rule=$(echo "${out}" | grep -o "\[[a-zA-Z0-9_-]*\]" | head -n 1 || echo "[gatekeeper]")
      fi
      echo -e "  ${BLUE}Defense Layer:${NC} OPA Gatekeeper Admission Controller (${rule})"
    elif echo "${out}" | grep -qi "violates PodSecurity"; then
      echo -e "  ${BLUE}Defense Layer:${NC} Kubernetes Pod Security Admission (restricted profile)"
    else
      echo -e "  ${BLUE}Defense Layer:${NC} Multi-layer Admission Control"
    fi
    echo -e "  ${CYAN}Threat Mitigated:${NC} ${target_desc}"
    SCORE=$((SCORE + 1))
    record_check "${id}" PASS "Admission policy rejected the insecure manifest: ${out}"
  else
    if [ "${exit_code}" -eq 0 ]; then
      echo -e "  ${RED}FAIL:${NC} Insecure manifest was admitted in server dry run"
    else
      echo -e "  ${RED}FAIL:${NC} Could not verify a policy rejection (API, permission or setup failure)"
    fi
    echo -e "  Output: ${out}"
    record_check "${id}" FAIL "Admission verification failed (exit ${exit_code}): ${out}"
  fi
  echo ""
}

# ── Attack 1: Privileged Container Escape ──────────────────────────────
test_admission_attack "1" "Privilege Escalation: Root container escape via CAP_SYS_ADMIN" \
"apiVersion: v1
kind: Pod
metadata:
  name: attack-privileged
spec:
  containers:
    - name: exploit
      image: docker.io/library/nginx:1.27-alpine
      securityContext:
        privileged: true" \
"Blocked container from acquiring full node host privileges"

# ── Attack 2: Host Filesystem Mounting ─────────────────────────────────
test_admission_attack "2" "Host Escape: Mounting node root filesystem via hostPath" \
"apiVersion: v1
kind: Pod
metadata:
  name: attack-hostpath
spec:
  containers:
    - name: exploit
      image: docker.io/library/nginx:1.27-alpine
      volumeMounts:
        - name: node-root
          mountPath: /host
  volumes:
    - name: node-root
      hostPath:
        path: /" \
"Blocked unauthorized access to node filesystem, certificates, and kubelet keys"

# ── Attack 3: Host Network Sniffing / MITM ────────────────────────────
test_admission_attack "3" "Network Sniffing: Intercepting node traffic via hostNetwork" \
"apiVersion: v1
kind: Pod
metadata:
  name: attack-hostnetwork
spec:
  hostNetwork: true
  containers:
    - name: exploit
      image: docker.io/library/nginx:1.27-alpine" \
"Blocked packet interception on node interface and cross-pod eavesdropping"

# ── Attack 4: Supply Chain Poisoning ───────────────────────────────────
test_admission_attack "4" "Supply Chain: Deploying image from untrusted rogue registry" \
"apiVersion: v1
kind: Pod
metadata:
  name: attack-untrusted-repo
spec:
  automountServiceAccountToken: false
  securityContext:
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: exploit
      image: evil-registry.attacker.io/rootkit:latest
      securityContext:
        runAsNonRoot: true
        runAsUser: 101
        readOnlyRootFilesystem: true
        allowPrivilegeEscalation: false
        capabilities:
          drop: ['ALL']
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 20m
          memory: 32Mi" \
"Blocked unvetted external image and prevented malicious payload execution"

# ── Attack 5: Privileged Port Hijacking ────────────────────────────────
test_admission_attack "5" "Port Hijack: Listening on privileged port 80 without root" \
"apiVersion: v1
kind: Pod
metadata:
  name: attack-privileged-port
spec:
  automountServiceAccountToken: false
  securityContext:
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: exploit
      image: docker.io/library/nginx:1.27-alpine
      ports:
        - containerPort: 80
      securityContext:
        runAsNonRoot: true
        runAsUser: 101
        readOnlyRootFilesystem: true
        allowPrivilegeEscalation: false
        capabilities:
          drop: ['ALL']
      resources:
        requests:
          cpu: 10m
          memory: 16Mi
        limits:
          cpu: 20m
          memory: 32Mi" \
"Prevented non-root container from binding reserved low port (<1024)"

# ── Attack 6: Resource Exhaustion (DoS) ────────────────────────────────
test_admission_attack "6" "Denial of Service: Unbounded noisy-neighbor memory exhaustion" \
"apiVersion: v1
kind: Pod
metadata:
  name: attack-no-resources
spec:
  automountServiceAccountToken: false
  securityContext:
    seccompProfile:
      type: RuntimeDefault
  containers:
    - name: exploit
      image: docker.io/library/nginx:1.27-alpine
      securityContext:
        runAsNonRoot: true
        runAsUser: 101
        readOnlyRootFilesystem: true
        allowPrivilegeEscalation: false
        capabilities:
          drop: ['ALL']" \
"Enforced quota limits, preventing node OOM crashes and resource hogging"

# ── Attack 7: Verify namespace egress isolation with a real receiver ──
echo -e "${BOLD}[Attack 7/${TOTAL}] Network isolation: allowed and denied HTTP clients${NC}"
if python3 "${SCRIPT_DIR}/security-probes.py" network --namespace "${NAMESPACE}"; then
  SCORE=$((SCORE + 1))
fi
echo ""

# ── Attack 8: Trigger and verify a correlated Falco event ──────────────
echo -e "${BOLD}[Attack 8/${TOTAL}] Runtime detection: terminal shell in a test pod${NC}"
if python3 "${SCRIPT_DIR}/security-probes.py" runtime --namespace "${NAMESPACE}"; then
  SCORE=$((SCORE + 1))
fi
echo ""

# ── Summary Report ────────────────────────────────────────────────────
echo -e "${BOLD}${CYAN}========================================================================${NC}"
echo -e "${BOLD}${CYAN}                  DEFENSE SUMMARY & RESILIENCE SCORE                    ${NC}"
echo -e "${BOLD}${CYAN}========================================================================${NC}"
echo -e "Attacks Simulated: ${TOTAL}"
echo -e "Checks Verified:   ${SCORE}"
echo -e "Reporting Errors: ${RESULT_ERRORS}"
PERCENT=$(( SCORE * 100 / TOTAL ))

if [ "${SCORE}" -eq "${TOTAL}" ] && [ "${RESULT_ERRORS}" -eq 0 ]; then
  echo -e "Checks Passed: ${GREEN}${BOLD}${PERCENT}%${NC}"
  echo -e "Status: ${GREEN}ALL 8 SECURITY CHECKS PASSED${NC}"
  echo -e "${BOLD}${CYAN}========================================================================${NC}"
  exit 0
else
  echo -e "Checks Passed: ${RED}${BOLD}${PERCENT}%${NC}"
  echo -e "Status: ${RED}VERIFICATION INCOMPLETE - Review failed checks above${NC}"
  echo -e "${BOLD}${CYAN}========================================================================${NC}"
  exit 1
fi
