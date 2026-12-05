locals {
  # 01 §3 layout inside the /20 (shown for 10.40.0.0/20):
  #   public   10.40.0.0/26  (a)  10.40.0.64/26 (b)
  #   private  10.40.2.0/24  (a)  10.40.3.0/24  (b)
  #   isolated 10.40.4.0/26  (a)  10.40.4.64/26 (b)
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
