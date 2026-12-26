---
template: home.html
title: Overview
description: Build a local Kubernetes security lab, inspect its controls, and test what they enforce.
hide:
  - navigation
  - toc
---

<div class="sk-home">
<section class="sk-hero sk-container" aria-labelledby="project-title">
  <div class="sk-hero-copy">
    <p class="sk-project-type"><span class="sk-small-shield" aria-hidden="true"></span> Open-source Kubernetes security lab</p>
    <h1 id="project-title">A practical lab for<br>Kubernetes security.</h1>
    <p class="sk-hero-description">Build a local Kubernetes cluster. Inspect the policies that protect it. Run the tests that show what gets through.</p>
    <div class="sk-actions">
      <a class="sk-button sk-button-primary" href="#get-started">Set up the lab <svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M5 12h14m-6-6 6 6-6 6"/></svg></a>
      <a class="sk-source-link" href="https://github.com/KADHIRAVANEG/secure-kube"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2a10 10 0 0 0-3.16 19.49c.5.09.68-.22.68-.48v-1.86c-2.78.6-3.37-1.18-3.37-1.18-.45-1.16-1.11-1.47-1.11-1.47-.91-.62.07-.61.07-.61 1 .07 1.53 1.03 1.53 1.03.89 1.53 2.34 1.09 2.91.83.09-.65.35-1.09.64-1.34-2.22-.25-4.56-1.11-4.56-4.94 0-1.09.39-1.98 1.03-2.68-.1-.25-.45-1.27.1-2.65 0 0 .84-.27 2.75 1.03A9.58 9.58 0 0 1 12 6.83c.85 0 1.71.11 2.51.34 1.91-1.3 2.75-1.03 2.75-1.03.55 1.38.2 2.4.1 2.65.64.7 1.03 1.59 1.03 2.68 0 3.84-2.34 4.68-4.57 4.93.36.31.68.92.68 1.85v2.76c0 .27.18.58.69.48A10 10 0 0 0 12 2Z"/></svg> Browse the source</a>
    </div>
    <p class="sk-local-note">Runs on your machine with Docker and kind.<br>Optional Terraform modules for AWS EKS and Google GKE.</p>
  </div>

  <div class="sk-blueprint" role="img" aria-label="Architecture: a workload passes admission policies before running in a Kubernetes cluster. Falco observes runtime activity and Talon handles configured responses.">
    <div class="sk-blueprint-heading"><span>Inside the lab</span><span class="sk-diagram-key"><i></i> Architecture overview</span></div>
    <div class="sk-request"><svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="m8 4-5 8 5 8m8-16 5 8-5 8m-3-17-2 18"/></svg><span>Your workload</span><code>deployment.yaml</code></div>
    <div class="sk-connector" aria-hidden="true"></div>
    <div class="sk-admission"><span>Admission policies</span><div><b>PSA</b><b>CEL</b><b>Gatekeeper</b></div></div>
    <div class="sk-connector" aria-hidden="true"></div>
    <div class="sk-cluster">
      <div class="sk-cluster-label"><img src="assets/logo.png" width="34" height="34" alt=""><span>Kubernetes cluster<small>kind / securekube</small></span></div>
      <div class="sk-node-row"><span><i></i>Control plane</span><span><i></i>Worker</span><span><i></i>Worker</span></div>
      <div class="sk-cluster-baseline"><span>NetworkPolicy</span><span>Least-privilege RBAC</span></div>
    </div>
    <div class="sk-runtime-flow"><span class="sk-flow-line" aria-hidden="true"></span><div><b>Falco</b><span>Observe activity</span></div><svg viewBox="0 0 24 24" fill="none" aria-hidden="true"><path d="M4 12h16m-6-6 6 6-6 6"/></svg><div><b>Talon</b><span>Configured response</span></div></div>
  </div>
</section>

<div class="sk-toolbelt"><div class="sk-container"><span>Built with familiar tools</span><ul aria-label="Project technologies"><li>Terraform</li><li>Kubernetes</li><li>OPA Gatekeeper</li><li>Falco</li><li>Argo CD</li></ul></div></div>

<section class="sk-section sk-container" aria-labelledby="controls-title">
  <div class="sk-section-heading"><div><h2 id="controls-title">Security architecture.</h2><p>From cluster setup to runtime response, each control has a specific job.</p></div><a class="sk-text-link" href="architecture/">Read the architecture <span aria-hidden="true">↗</span></a></div>
  <div class="sk-explorer" data-layer-explorer>
    <div class="sk-layer-tabs" role="tablist" aria-label="Security layers" aria-orientation="vertical" hidden>
      <button type="button" role="tab" id="tab-infrastructure" aria-controls="layer-infrastructure" aria-selected="true" tabindex="0"><span>01</span> Infrastructure <b aria-hidden="true">›</b></button>
      <button type="button" role="tab" id="tab-network" aria-controls="layer-network" aria-selected="false" tabindex="-1"><span>02</span> Network isolation <b aria-hidden="true">›</b></button>
      <button type="button" role="tab" id="tab-identity" aria-controls="layer-identity" aria-selected="false" tabindex="-1"><span>03</span> Identity & access <b aria-hidden="true">›</b></button>
      <button type="button" role="tab" id="tab-admission" aria-controls="layer-admission" aria-selected="false" tabindex="-1"><span>04</span> Native admission <b aria-hidden="true">›</b></button>
      <button type="button" role="tab" id="tab-policy" aria-controls="layer-policy" aria-selected="false" tabindex="-1"><span>05</span> Policy as code <b aria-hidden="true">›</b></button>
      <button type="button" role="tab" id="tab-runtime" aria-controls="layer-runtime" aria-selected="false" tabindex="-1"><span>06</span> Runtime detection <b aria-hidden="true">›</b></button>
      <button type="button" role="tab" id="tab-response" aria-controls="layer-response" aria-selected="false" tabindex="-1"><span>07</span> Active response <b aria-hidden="true">›</b></button>
    </div>
    <div class="sk-layer-panels">
      <section id="layer-infrastructure" aria-labelledby="tab-infrastructure"><p class="sk-layer-tool">Terraform + kind</p><h3>Start with a reproducible cluster.</h3><p>A local control plane and two worker nodes, provisioned from versioned configuration. Inspect the API server settings, audit policy, and network setup before adding workloads.</p><div class="sk-layer-file"><span>Explore the configuration</span><code>terraform/kind/</code></div><a class="sk-text-link" href="architecture/">How the cluster fits together <span aria-hidden="true">↗</span></a></section>
      <section id="layer-network" aria-labelledby="tab-network"><p class="sk-layer-tool">Calico + NetworkPolicy</p><h3>Make network access explicit.</h3><p>The default namespace starts with deny-all ingress and egress, with a DNS exception. Add scoped rules for the connections an application needs, then test allowed and denied paths.</p><div class="sk-layer-file"><span>Explore the configuration</span><code>kustomize/base/network-policies/</code></div><a class="sk-text-link" href="networking/">Work with network policies <span aria-hidden="true">↗</span></a></section>
      <section id="layer-identity" aria-labelledby="tab-identity"><p class="sk-layer-tool">Kubernetes RBAC</p><h3>Give workloads a smaller permission set.</h3><p>Inspect namespaced roles, service accounts, and explicit resource permissions. The workload service account disables automatic token mounting and has no Secret-reading permission.</p><div class="sk-layer-file"><span>Explore the configuration</span><code>kustomize/base/rbac/</code></div><a class="sk-text-link" href="architecture/">Understand the access model <span aria-hidden="true">↗</span></a></section>
      <section id="layer-admission" aria-labelledby="tab-admission"><p class="sk-layer-tool">Pod Security Admission + CEL</p><h3>Check workloads before they run.</h3><p>Restricted Pod Security labels and native admission policies check workload settings inside Kubernetes. See the validation expressions and test the cases that should be rejected.</p><div class="sk-layer-file"><span>Explore the configuration</span><code>kustomize/base/vap/</code></div><a class="sk-text-link" href="operations-guide/">Run the policy checks <span aria-hidden="true">↗</span></a></section>
      <section id="layer-policy" aria-labelledby="tab-policy"><p class="sk-layer-tool">OPA Gatekeeper</p><h3>Keep custom rules in version control.</h3><p>Rego templates add checks for image registries, host access, resource settings, and container security. The image-signature annotation check is audit-only; it is not cryptographic signature enforcement.</p><div class="sk-layer-file"><span>Explore the configuration</span><code>gatekeeper/constraint-templates/</code></div><a class="sk-text-link" href="architecture/">Inspect the policy design <span aria-hidden="true">↗</span></a></section>
      <section id="layer-runtime" aria-labelledby="tab-runtime"><p class="sk-layer-tool">Falco + modern eBPF</p><h3>Observe what happens after admission.</h3><p>Falco evaluates runtime activity against detection rules. The test runner triggers a terminal shell and requires a fresh alert matching the test pod, namespace, and unique command marker.</p><div class="sk-layer-file"><span>Explore the configuration</span><code>helm/falco-values.yaml</code></div><a class="sk-text-link" href="active-defense/">Understand runtime detection <span aria-hidden="true">↗</span></a></section>
      <section id="layer-response" aria-labelledby="tab-response"><p class="sk-layer-tool">Falco Talon</p><h3>Verify the response, not just the alert.</h3><p>Talon can request pod termination when an event matches a response rule. Verification requires a fresh Talon success event and disappearance of the original test pod before cleanup.</p><div class="sk-layer-file"><span>Explore the configuration</span><code>helm/falco-talon-values.yaml</code></div><a class="sk-text-link" href="active-defense/">Test the response pipeline <span aria-hidden="true">↗</span></a></section>
    </div>
  </div>
</section>

<section class="sk-start-section" id="get-started" aria-labelledby="start-title"><div class="sk-container sk-start-layout">
  <div><h2 id="start-title">Local setup.</h2><p>Clone the repository and provision the lab with Make. Keep the configuration, policies, and test scripts open while you explore.</p><a class="sk-text-link" href="operations-guide/">Prerequisites & operations guide <span aria-hidden="true">↗</span></a><p class="sk-prerequisites">Requires Docker, kind, Terraform, kubectl, Helm, and Python 3.11+. Deployment time depends on your machine and image downloads.</p></div>
  <div class="sk-command-area"><div class="sk-command-heading"><span>Local setup</span><button type="button" class="sk-copy" data-copy-target="setup-command" hidden>Copy commands</button><span class="sk-copy-status" aria-live="polite"></span></div><pre id="setup-block"><code id="setup-command">git clone https://github.com/KADHIRAVANEG/secure-kube.git
cd secure-kube
export KUBECONFIG="$(pwd)/demo.kubeconfig"
export KUBE_CONTEXT=kind-securekube
make deploy</code></pre><div class="sk-command-note"><code>make test-offline</code><span>Check policies without a running cluster.</span></div></div>
  <details class="sk-docker-option"><summary>Use the bundled Docker tooling instead</summary><p>The tooling image includes the deployment CLIs. Docker and access to its daemon are still required. Mounting the Docker socket gives the container control of the host's Docker daemon.</p><pre id="docker-block"><code>docker run --rm -it \
  -v /var/run/docker.sock:/var/run/docker.sock \
  -v "$(pwd):$(pwd)" -w "$(pwd)" \
  -e KUBECONFIG="$(pwd)/demo.kubeconfig" \
  -e KUBE_CONTEXT=kind-securekube \
  ghcr.io/kadhiravaneg/secure-kube:latest make deploy</code></pre></details>
</div></section>

<section class="sk-section sk-container sk-observe" aria-labelledby="observe-title"><div class="sk-observe-copy"><h2 id="observe-title">Configuration & verification.</h2><p>Review configuration drift in Argo CD. Open Grafana for cluster metrics and Falco alerts. The dashboards support the investigation; test results supply the verification evidence.</p><a class="sk-text-link" href="operations-guide/#2-accessing-web-dashboards-credentials">Open the dashboards <span aria-hidden="true">↗</span></a><div class="sk-evidence-note"><span>Repeatable verification</span><p><code>make attack</code> checks admission, connectivity, and runtime detection. Use JSONL reports to keep the result and its evidence together.</p></div></div><figure><img src="screenshots/argocd-dashboard.png" alt="Argo CD application view showing SecureKube Helm releases and policy applications" loading="lazy" width="1600" height="900"><figcaption>Argo CD applications from a project deployment. Status varies with your cluster.</figcaption></figure></section>

<section class="sk-resource-section"><div class="sk-container"><div class="sk-section-heading"><div><h2>Project documentation.</h2><p>Read the decisions, change a control, or contribute a test.</p></div></div><div class="sk-resource-links"><a href="architecture/"><span>Architecture</span><p>How the components fit together and the tradeoffs behind them.</p><b aria-hidden="true">↗</b></a><a href="operations-guide/"><span>Operations guide</span><p>Deployment, verification, dashboards, and troubleshooting.</p><b aria-hidden="true">↗</b></a><a href="security-policy/"><span>Security & limitations</span><p>Understand the project scope and report a security issue.</p><b aria-hidden="true">↗</b></a><a href="contributing/"><span>Contribute</span><p>Improve a policy, add a test, or help with the documentation.</p><b aria-hidden="true">↗</b></a></div></div></section>
</div>
