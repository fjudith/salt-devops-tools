# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import trivy with context %}
include:
  - .cleanup
  {%- if trivy.enabled %}
  - .install
  {%- else %}
  - .teardown
  {%- endif %}
