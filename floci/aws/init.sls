# -*- coding: utf-8 -*-
# vim: ft=jinja

{% from tpldir ~ "/map.jinja" import floci with context %}

include:
  {%- if floci.enabled %}
  - .install
  {%- elif not floci.enabled %}
  - .teardown
  {% endif %}
