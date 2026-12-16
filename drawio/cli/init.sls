# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import drawio with context %}
include:
  {%- if drawio.enabled %}
  - .install
  {%- else %}
  - .teardown
  {%- endif %}
