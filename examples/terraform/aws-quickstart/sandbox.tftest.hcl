mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = {
      names = ["us-west-2c", "us-west-2a", "us-west-2b"]
    }
  }

  mock_data "aws_ssm_parameter" {
    defaults = {
      value = "ami-0123456789abcdef0"
    }
  }
}

run "private_web" {
  command = plan

  variables {
    aws_region = "us-west-2"
  }

  assert {
    condition     = aws_subnet.private[*].availability_zone == ["us-west-2a", "us-west-2b"]
    error_message = "Use two zones returned by the selected region."
  }

  assert {
    condition = length(aws_instance.web) == 2 && alltrue([
      for web in aws_instance.web : !web.associate_public_ip_address &&
      web.user_data == file("${path.module}/user_data.sh")
    ])
    error_message = "Launch two private instances with the original boot script."
  }
}
