# -*- coding: utf-8 -*-
# vim: ft=jinja
{% from tpldir ~ "/map.jinja" import bleachbit with context %}
include:
  {%- if bleachbit.enabled %}
  - .install
  {%- else %}
  - .teardown
  {%- endif %}
