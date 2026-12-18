variable "cluster_name" {
  description = "Name of the kind cluster"
  type        = string
  default     = "securekube"

  validation {
    condition     = can(regex("^[a-z0-9]([a-z0-9-]*[a-z0-9])?$", var.cluster_name)) && length(var.cluster_name) <= 40
    error_message = "Use a lowercase DNS label of at most 40 characters for the cluster name."
  }
}

variable "enable_network_policy_cni" {
  description = "Install Calico so NetworkPolicy (default-deny) is actually enforced. kind-config.yaml already disables the default CNI to match; toggling this only controls whether Calico gets installed."
  type        = bool
  default     = true
}
