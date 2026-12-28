# Custom VPC + regional subnet for Cloud Run Direct VPC Egress (zero VMs, zero VPC Access Connectors)
resource "google_compute_network" "crm_vpc" {
  name                    = "${var.service_name}-vpc"
  auto_create_subnetworks = false

  depends_on = [google_project_service.required]
}

resource "google_compute_subnetwork" "cloud_run_egress" {
  name                     = "${var.service_name}-egress-subnet"
  ip_cidr_range            = var.vpc_subnet_cidr
  region                   = var.region
  network                  = google_compute_network.crm_vpc.id
  private_ip_google_access = true
}

# Private Services Access peering range for Cloud SQL Private IP only
resource "google_compute_global_address" "private_sql_range" {
  name          = "${var.service_name}-private-sql-range"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 20
  network       = google_compute_network.crm_vpc.id
}

resource "google_service_networking_connection" "private_vpc_connection" {
  network                 = google_compute_network.crm_vpc.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.private_sql_range.name]

  depends_on = [google_project_service.required]
}
