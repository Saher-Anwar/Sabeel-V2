locals {
  # Fixed /20 per environment, so adding or removing one never moves another (CR-5). For 10.40.0.0/16:
  # shared (public) 10.40.0.0/20, prod 10.40.16.0/20, staging 10.40.32.0/20, dev 10.40.48.0/20.
  block_index  = { prod = 1, staging = 2, dev = 3 }
  shared_block = cidrsubnet(var.vpc_cidr, 4, 0)
  env_blocks   = { for e in var.environments : e => cidrsubnet(var.vpc_cidr, 4, local.block_index[e]) }

  zones = { a = { az = var.availability_zones[0], index = 0 }, b = { az = var.availability_zones[1], index = 1 } }

  public = { for k, z in local.zones : k => { az = z.az, cidr = cidrsubnet(local.shared_block, 6, z.index) } }

  # 01 §3 offsets inside each /20: private x.2.0/24 and x.3.0/24, isolated x.4.0/26 and x.4.64/26.
  tiers = merge([
    for e, block in local.env_blocks : {
      for k, z in local.zones : "${e}-${k}" => {
        env      = e
        zone     = k
        az       = z.az
        private  = cidrsubnet(block, 4, 2 + z.index)
        isolated = cidrsubnet(block, 6, 16 + z.index)
      }
    }
  ]...)

  private_cidrs = sort([for t in local.tiers : t.private])
}
