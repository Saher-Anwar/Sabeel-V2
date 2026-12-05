locals {
  # 01 §3 layout, for 10.40.0.0/20: public 10.40.0.0/26, .0.64/26; private 10.40.2.0/24, .3.0/24;
  # isolated 10.40.4.0/26, .4.64/26.
  zones = {
    a = {
      az       = var.availability_zones[0]
      public   = cidrsubnet(var.vpc_cidr, 6, 0)
      private  = cidrsubnet(var.vpc_cidr, 4, 2)
      isolated = cidrsubnet(var.vpc_cidr, 6, 16)
    }
    b = {
      az       = var.availability_zones[1]
      public   = cidrsubnet(var.vpc_cidr, 6, 1)
      private  = cidrsubnet(var.vpc_cidr, 4, 3)
      isolated = cidrsubnet(var.vpc_cidr, 6, 17)
    }
  }

  private_cidrs = [for z in local.zones : z.private]
}
