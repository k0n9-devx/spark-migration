insert overwrite table dw.dw_risk_config
select risk_flow_id,
       score_set,
       concat(if(instr(r.name,'集成')>0,'es',''),substr(r.name,instr(r.name,'V'),6)) as score_set_name,
       g.time_updated as start_time,
       if((lead(g.time_updated) over (partition by risk_flow_id order by bigint(g.time_updated))) is null,
           string((bigint(unix_timestamp('${p_date}', 'yyyyMMdd')) + 86400) * 1000),
           (lead(g.time_updated) over (partition by risk_flow_id order by bigint(g.time_updated)))) as end_time
  from (select risk_flow_id,
               score_set,
               first_time,
               time_updated
          from (select risk_flow_id,
                       score_set,
                       time_updated,
                       first_value(time_updated) over (partition by risk_flow_id order by bigint(time_updated)) as first_time,
                       row_number() over (partition by risk_flow_id,score_set order by bigint(time_updated)) as rank
                  from (select cast(id as int) as risk_flow_id,
                               substr(get_json_object(states,'$.states.actions.condition.ruleSetId'),instr(get_json_object(states,'$.states.actions.condition.ruleSetId'),']')-3,3) as score_set,
                               time_updated
                          from ods_sdm.sdm_risk_flow_aud --这张表是每天拉个全量表，需要加分区查询
                         where int(id) >= 113
                           and dt = '${p_date}') t
                ) f
         where rank = 1 ) g                 --取分流对应的放款打分卡最早修改的那条记录
  join ods_fdm.fdm_rule_set r
    on g.score_set = r.id
   and r.dt = '${p_date}'
   and instr(r.name,'复贷') = 0
   and instr(r.name,'模型') > 0
   and instr(r.name,'deprecated') = 0
   and instr(r.name,'大赦天下') = 0
;

insert overwrite table dw.dw_risk_rule_set
select risk_flow_id,
       trace_id,
	   rule_set_id,
	   decision,
	   score,
	   hit_time
  from (select f.risk_flow_id,
               r.trace_id,
               r.rule_set_id,
               r.decision,
               double(r.score) as score,
               r.hit_time,
               row_number() over (partition by r.trace_id,r.rule_set_id order by bigint(r.hit_time) desc) as rank
          from (select risk_flow_id,
		               id
				  from ods_sdm.sdm_risk_flow_trace_inc
				 where int(risk_flow_id) >= 113) f
          join ods_sdm.sdm_rule_set_hit_event_inc r
		    on f.id = r.trace_id
          join (select '184' as rule_set_id union ALL
          	    select '373' as rule_set_id union ALL
          	    select '464' as rule_set_id union ALL
          	    select score_set as rule_set_id
				  from dw.dw_risk_config
				 group by score_set) s
		    on r.rule_set_id = s.rule_set_id) t
 where rank = 1
;

insert overwrite table dw.dw_risk_score
select a.risk_flow_id,
       a.trace_id,
	   a.rule_set_id,
	   a.decision,
	   a.score,
	   a.hit_time,
       c.score_set as score_set,
       c.score_set_name
  from dw.dw_risk_rule_set a
  join dw.dw_risk_config c
    on a.risk_flow_id = c.risk_flow_id
   and a.rule_set_id = c.score_set
 where a.hit_time between c.start_time and c.end_time
;

insert overwrite table dw.dw_risk_user_type
select a.loan_account_id,
       a.old_user_type,
       a.old_credit,
	   t.order1_credit,
	   t.order1_time_payout,
	   t.order1_product_user_type,
	   t.index1_prin_ratio,
	   t.order1_product_type,
	   t.order1_terms,
	   t.order1_principal
  from (--最初授信额度
	    select loan_account_id,
	           user_type as old_user_type,
	           double(total_credits) as old_credit,
	           row_number() over (partition by loan_account_id order by bigint(time_updated)) as rank
	      from ods_sdm.sdm_loan_user_credits_info_aud_inc
	     where double(total_credits) > 0
	       and time_accepted is not null
	       and bigint(time_created) >= 1514736000000 --string(unix_timestamp('2018-01-01','yyyy-MM-dd')*1000)
	     ) a
  left join (--首贷信息
			  select a.loan_account_id,
			         a.total_credits order1_credit,
			         from_unixtime(bigint(a.time_payout / 1000),'yyyy-MM-dd') as order1_time_payout,
			         a.product_user_type as order1_product_user_type,
			         double(i.principal)/double(a.principal) as index1_prin_ratio,
			         if(double(i.principal)/double(a.principal) between 0.89 and 0.95,'扭曲小额',
 			            if(double(a.principal) <= 3000 and double(i.principal)/double(a.principal) between 0.39 and 0.45,'扭曲大额',
  		          	    if(double(a.principal) = 1500 and double(i.principal)/double(a.principal) between 0.39 and 0.45,'低配扭曲大额',
   		          	    if(a.id is null,null,'普通产品')))) as order1_product_type,
			         int(a.terms) as order1_terms,
			         double(a.principal) as order1_principal
			    from (select aud.loan_account_id,
			                 o.id,
			                 o.time_payout,
			                 o.terms,
			                 o.principal,
			                 o.product_user_type,
			                 double(aud.total_credits) total_credits,
			 		         bigint(aud.time_opt) time_opt,
			                 row_number() over (partition by aud.loan_account_id order by bigint(aud.time_updated) desc) as rank
			            from ods_sdm.sdm_loan_user_credits_info_aud_inc aud
			            join ods_fdm.fdm_cash_loan_order o
			              on aud.loan_account_id = o.account_id
			 	         and o.order_seq = '1'
			             and o.status in ('C','R')
			             and o.dt = '${p_date}'
			 		   where double(aud.total_credits) > 0
			 		     and aud.time_accepted is not null
			 		     and bigint(aud.time_opt) <= bigint(o.time_payout)
			 			 and bigint(aud.time_created) >= 1514736000000) a     --string(unix_timestamp('2018-01-01','yyyy-MM-dd')*1000)
			    left join ods_fdm.fdm_cash_loan_instalment i
			      on a.id = i.order_id
			     and i.`index` = '1'
			     and i.status in ('C','I')
			     and i.dt = '${p_date}'                      --date_format(date_sub(current_date(),1),'yyyyMMdd')
			   where a.rank = 1) t
    on a.loan_account_id = t.loan_account_id
 where a.rank = 1
;

insert overwrite table dw.dw_risk_finish
select if(l.app_id = '1','现金借款',if(l.app_id = '2','洋钱罐借款',null)) as app,
       c.loan_account_id,
       c.trace_id,
       from_unixtime(bigint(c.time_created / 1000),'yyyy-MM-dd') as finish_date,
       s.risk_flow_id,
       if(c1.decision = 'T',1,0) as set184,
       if(c2.decision = 'T',1,0) as set373,
       if(c1.decision = 'T' and c2.decision = 'T',1,0) as cut_approve,
       case when c1.decision = 'T' and c2.decision = 'T' and c3.decision = 'T' then '自然量'
       	    when c1.decision = 'T' and c2.decision = 'T' and c3.decision = 'F' then '非自然量'
            when n.act_id is null and n.channel_name in ('ZEBRA_CAMPAIGN','DAIKUAN_CASH_LOAN') then '非自然量'
            when n.act_id is null then '自然量'
       	    else '非自然量'
	   end as natural,
       case when n.act_id is null and n.channel_name in ('ZEBRA_CAMPAIGN','DAIKUAN_CASH_LOAN') then '特殊渠道量'
       	    when n.act_id is null then '自然量'
       	    when n.act_id is not null and a.ads_type='S' then '短信'
       	    when n.act_id is not null and a.ads_type='M' then 'H5'
       	    when n.act_id is not null then '其他渠道量'
       	    else null
	   end as channel1,
       n.channel_name,
       n.act_id,
       a.title, --分期乐/万卡
       a.stat, --fenqile_daikuan/wanka_daikuan_lhdl
       substr(a.stat,1,instr(a.stat,'_')-1) as channel2,
       a.ads_type,
       s.score_set,
       s.score_set_name,
       s.score,
       if(c.time_accepted is not null,1,0) as approve,
       from_unixtime(bigint(c.time_accepted / 1000),'yyyy-MM-dd') as date_accepted,
       u.old_user_type,--最初user_type
       u.old_credit,--最初授信额度
       u.order1_credit, --借首贷时额度
       u.order1_time_payout,
       u.order1_product_user_type,
       u.order1_product_type,
       u.order1_terms,
       u.order1_principal
  from ods_fdm.fdm_loan_user_credits_info c
  join ods_fdm.fdm_loan_account l
    on c.loan_account_id = l.id
   and l.app_id in ('1','2')
   and l.is_internal = 'F'
   and l.dt = '${p_date}'
  join dw.dw_risk_score s
    on c.trace_id = s.trace_id
  left join dw.dw_risk_rule_set c1
    on c.trace_id = c1.trace_id
   and c1.rule_set_id = '184'
  left join dw.dw_risk_rule_set c2
    on c.trace_id = c2.trace_id
   and c2.rule_set_id = '373'
  left join dw.dw_risk_rule_set c3
    on c.trace_id = c3.trace_id
   and c3.rule_set_id = '464'
  left join dw.dw_risk_user_type u
    on c.loan_account_id = u.loan_account_id
  left join ods_fdm.fdm_loan_register_channel_info n
    on c.loan_account_id = n.loan_account_id
   and n.dt = '${p_date}'
  left join ods_fdm.fdm_web_operation_activity_config a
    on n.act_id = a.id
   and a.dt = '${p_date}'
 where c.dt = '${p_date}'
;

insert overwrite table dw.dw_risk_finish_dist
select ceil((cume_dist() over (partition by score_set order by cut_approve desc,ceil(score/0.0001)*0.0001))*100) as dist_group,--整体过件率
       ceil((cume_dist() over (partition by score_set order by if(natural='自然量',1,0) desc, cut_approve desc, ceil(score/0.0001)*0.0001))*100) as natural1_dist_group,--自然量绝对过件率
       ceil((cume_dist() over (partition by score_set order by if(natural='自然量',1,0),cut_approve desc, ceil(score/0.0001)*0.0001))*100) as natural0_dist_group,--非自然量绝对过件率
       app,
       loan_account_id,
       trace_id,
       finish_date,
       risk_flow_id,
       set184,
       set373,
       cut_approve,
       natural,
       channel1,
       channel_name,
       act_id,
       title,  --分期乐/万卡
       stat,
       channel2,
       ads_type,
       score_set,
       score_set_name,
       score,
       approve,
       date_accepted,
       old_user_type,--最初user_type
       old_credit,--最初授信额度
       order1_credit, --借首贷时额度
       order1_time_payout,
       order1_product_user_type,
       order1_product_type,
       order1_terms,
       order1_principal
  from dw.dw_risk_finish
;

insert overwrite table dw.dw_risk_bill
select loan_account_id,
       dist_group,
	   natural1_dist_group,
	   natural0_dist_group,
	   app,
	   finish_date,
	   risk_flow_id,
	   cut_approve,
	   natural,
	   channel1,
	   channel2,
	   score_set,
	   score_set_name,
	   score,
	   approve,
	   old_credit,
	   order1_credit,
	   order1_time_payout,
	   order1_product_user_type,
	   order1_product_type,
	   reloan_risk_flow_id,
	   order_time_created,
	   order_id,
	   order_seq,
	   product_type,
	   product_user_type,
	   status,
	   terms,
	   order_principal,
	   order_time_payout,
	   order_billing_date,
	   order_time_completed,
	   reloan_month,
	   term,
	   principal,
	   billing_date,
	   time_completed,
	   flag1,
	   flag3,
	   flag7,
	   flag31,
	   delq_days,
	   e31_unpaid,
       if(flag1=0,null,if(int(delq_days) >= 1,1,0)) as delq1,
       if(flag3=0,null,if(int(delq_days) >= 3,1,0)) as delq3,
       if(flag7=0,null,if(int(delq_days) >= 7,1,0)) as delq7,
       if(flag31=0,null,if(e31_unpaid > 0,1,0)) as delq31
  from (select o.account_id loan_account_id,
	     	   f.dist_group,
	     	   f.natural1_dist_group,
	     	   f.natural0_dist_group,
	     	   f.app,
	     	   f.finish_date,
	     	   f.risk_flow_id,
	     	   f.cut_approve,
	     	   f.natural,
	     	   f.channel1,
	     	   f.channel2,
	     	   f.score_set,
	     	   f.score_set_name,
	     	   f.score,
	     	   f.approve,
	     	   f.old_credit,
	     	   f.order1_credit,
	     	   f.order1_time_payout,
	     	   f.order1_product_user_type,
	     	   f.order1_product_type,
	     	   t.risk_flow_id as reloan_risk_flow_id,
	     	   o.time_created as order_time_created,
	     	   o.id as order_id,
	     	   int(o.order_seq) as order_seq,
	     	   if(double(i1.principal)/double(o.principal) between 0.89 and 0.95,'扭曲小额',
	     	      if(double(o.principal)<=3000 and double(i1.principal)/double(o.principal) between 0.39 and 0.45,'扭曲大额',
	     	   	  if(double(o.principal)=1500 and double(i1.principal)/double(o.principal) between 0.39 and 0.45,'低配扭曲大额',
	     	   	  if(o.id is null,null,'普通产品')))) as product_type,
	     	   o.product_user_type,
	     	   o.status,
	     	   int(o.terms) as terms,
	     	   double(o.principal) as order_principal,
	     	   from_unixtime(bigint(o.time_payout / 1000),'yyyy-MM-dd') as order_time_payout,
	     	   from_unixtime(bigint(o.billing_date / 1000),'yyyy-MM-dd') as order_billing_date,
	     	   from_unixtime(bigint(o.time_completed / 1000),'yyyy-MM-dd') as order_time_completed,
	     	   from_unixtime(bigint(o.time_payout / 1000),'yyyyMM') as reloan_month,
	     	   int(i.`index`) as term,
	     	   double(i.principal) as principal,
	     	   from_unixtime(bigint(i.billing_date / 1000),'yyyy-MM-dd') as billing_date,
	     	   from_unixtime(bigint(i.time_completed / 1000),'yyyy-MM-dd') as time_completed,
	     	   IF(from_unixtime(bigint(i.billing_date / 1000),'yyyy-MM-dd') <= from_unixtime(unix_timestamp('${p_date}', 'yyyyMMdd'),'yyyy-MM-dd'),1,0) as flag1 ,--原始脚本是用当前日期减去1天
	     	   IF(from_unixtime(bigint(i.billing_date / 1000),'yyyy-MM-dd') <= date_sub(from_unixtime(unix_timestamp('${p_date}', 'yyyyMMdd'),'yyyy-MM-dd'),2),1,0) as flag3 ,--原始脚本是用当前日期减去3天
	     	   IF(from_unixtime(bigint(i.billing_date / 1000),'yyyy-MM-dd') <= date_sub(from_unixtime(unix_timestamp('${p_date}', 'yyyyMMdd'),'yyyy-MM-dd'),6),1,0) as flag7 ,--原始脚本是用当前日期减去7天
	     	   IF(from_unixtime(bigint(i.billing_date / 1000),'yyyy-MM-dd') <= date_sub(from_unixtime(unix_timestamp('${p_date}', 'yyyyMMdd'),'yyyy-MM-dd'),30),1,0) as flag31 ,--原始脚本是用当前日期减去31天
	     	   case when i.billing_date >= i.time_completed or i.billing_date >= string(unix_timestamp('${p_date}','yyyyMMdd') * 1000 + 86400000) then 0
	     	   	    when i.billing_date < i.time_completed then datediff(from_unixtime(bigint(i.time_completed / 1000),'yyyy-MM-dd'),from_unixtime(bigint(i.billing_date / 1000),'yyyy-MM-dd'))
	     	   	    when i.time_completed is null then datediff(from_unixtime(unix_timestamp('${p_date}', 'yyyyMMdd') + 86400,'yyyy-MM-dd'),from_unixtime(bigint(i.billing_date/1000),'yyyy-MM-dd'))
	     	   	    else null
	     	   end as delq_days,
	     	   double(e31.order_unpaid_principal) as e31_unpaid
	      from ods_fdm.fdm_cash_loan_order o
	      left join dw.dw_risk_finish_dist f
	        on f.loan_account_id = o.account_id
	      join ods_fdm.fdm_cash_loan_instalment i1
	        on o.id = i1.order_id
	       and i1.status in ('C','I')
	       and i1.`index` = '1'
	       and i1.dt = '${p_date}'
	      join ods_fdm.fdm_cash_loan_instalment i
	        on o.id = i.order_id
	       and i.status in ('C','I')
	       and i.dt = '${p_date}'
	      left join ods_sdm.sdm_risk_flow_trace_inc t
	        on o.trace_id = t.id
	      left join ods_sdm.sdm_cash_loan_overdue_event_inc e31
	        on i.id = e31.instalment_id
	       and e31.overdue_days = '31'
	     where o.dt = '${p_date}'
	       and o.status in ('C','R')
	       and int(o.terms) in (6,12,24)
	       and bigint(o.time_payout) > 1517414400000 --string(unix_timestamp('2018-02-01','yyyy-MM-dd')*1000)) t
         )t;

insert overwrite table dw.dw_risk_order
select loan_account_id,
       dist_group,
       natural1_dist_group,
       natural0_dist_group,
       app,
       finish_date,
       risk_flow_id,
       cut_approve,
       natural,
       channel1,
       channel2,
       score_set,
       score_set_name,
       score,
       approve,
       old_credit,
       order1_credit,
       order1_time_payout,
       order1_product_user_type,
       order1_product_type,
       reloan_risk_flow_id,
	   order_time_created,
       order_id,
       order_seq,
       product_type,
       product_user_type,
	   status,
       terms,
       order_principal,
       order_time_payout,
       order_billing_date,
       order_time_completed,
       max(bigint(delq_days)) as max_delq_days,
	     --每一期是否有逾期表现
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(flag1),'null'))))),'\\d+\:',''),',') as flag1,
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(flag3),'null'))))),'\\d+\:',''),',') as flag3,
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(flag7),'null'))))),'\\d+\:',''),',') as flag7,
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(flag31),'null'))))),'\\d+\:',''),',') as flag31,
       --每一期是否逾期
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(delq1),'null'))))),'\\d+\:',''),',') as delq1,
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(delq3),'null'))))),'\\d+\:',''),',') as delq3,
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(delq7),'null'))))),'\\d+\:',''),',') as delq7,
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(delq31),'null'))))),'\\d+\:',''),',') as delq31,
       --每一期逾期剩余未还金额
       split(regexp_replace(concat_ws(',',sort_array(collect_list(concat_ws(':',lpad(string(term),3,'0'),nvl(string(e31_unpaid),'null'))))),'\\d+\:',''),',') as unpaid
  from dw.dw_risk_bill
 GROUP BY loan_account_id,
          dist_group,
          natural1_dist_group,
          natural0_dist_group,
          app,
          finish_date,
          risk_flow_id,
          cut_approve,
          natural,
          channel1,
          channel2,
          score_set,
          score_set_name,
          score,
          approve,
          old_credit,
          order1_credit,
          order1_time_payout,
          order1_product_user_type,
          order1_product_type,
          reloan_risk_flow_id,
		  order_time_created,
          order_id,
          order_seq,
          product_type,
          product_user_type,
		  status,
          terms,
          order_principal,
          order_time_payout,
          order_billing_date,
          order_time_completed
;
--复贷逾期
--提额(额度改变)
insert overwrite table dw.dw_risk_reloan_credits_change
select o.account_id as loan_account_id,
       o.id as order_id,
       o.order_seq as order_seq,
       r.risk_flow_id as risk_flow_id,
       o.time_created as time_created,
       o.principal as order_principal,
       o.status as order_status,
       s2.`data` as bf_credit,
       s3.`data` as af_credit,
       s4.`data` as bf_user_type,
       s5.`data` as af_user_type
  from ods_fdm.fdm_cash_loan_order as o
  left join  ods_sdm.sdm_risk_flow_trace_inc as r
    on o.trace_id = r.id
  left join ods_sdm.sdm_risk_data_snapshot s0
    on s0.external_id = o.id
   and s0.data_type_id = 0
   and s0.event_type_id = '1' --快照时最大逾期天数
  left join ods_sdm.sdm_risk_data_snapshot s2
    on s2.external_id = o.id
   and s2.data_type_id = 2
   and s2.event_type_id = '1' --快照前的credit
  left join ods_sdm.sdm_risk_data_snapshot s3
    on s3.external_id = o.id
   and s3.data_type_id = 3
   and s3.event_type_id = '1' --快照后的credit
  left join ods_sdm.sdm_risk_data_snapshot s4
    on s4.external_id = o.id
   and s4.data_type_id = 4
   and s4.event_type_id = '1' --快照前的user_type
  left join ods_sdm.sdm_risk_data_snapshot s5
    on s5.external_id = o.id
   and s5.data_type_id = 5
   and s5.event_type_id = '1' --快照后的user_type
 where o.dt = '${p_date}'
   and (o.order_seq > 1 or o.order_seq is null)
   and s0.`data` = 0
   and int(s2.`data`) < int(s3.`data`)
   and o.status in ('C', 'R', 'J')
;

set hive.mapred.supports.subdirectories=true;
set mapreduce.input.fileinputformat.input.dir.recursive=true;
insert overwrite table dw.dw_risk_remove_orders_all
select o_next.id as order_id,
       o_next.terms as terms,
       risk_flow_id
  from (select cc.loan_account_id as loan_account_id,
               cc.risk_flow_id as risk_flow_id,
               min(bigint(o.order_seq)) as next_order_seq
          from dw.dw_risk_reloan_credits_change as cc
          join ods_fdm.fdm_cash_loan_order as o
            on cc.loan_account_id = o.account_id
           and o.dt = '${p_date}'
         where cc.order_status = 'J'  --当前笔拒绝
           and cc.time_created < o.time_created
           and o.order_seq is not null
         group by cc.loan_account_id,
                  cc.risk_flow_id) next_order
  join ods_fdm.fdm_cash_loan_order as o_next
    on next_order.loan_account_id = o_next.account_id
   and next_order.next_order_seq = o_next.order_seq
   and o_next.dt = '${p_date}'
 union all
--当前笔继续，下一笔提额
select o.id as order_id,
       o.terms as terms,
       risk_flow_id
  from dw.dw_risk_reloan_credits_change as cc
  join ods_fdm.fdm_cash_loan_order as o
    on cc.loan_account_id = o.account_id
   and int(cc.order_seq) + 1 = int(o.order_seq)
 where cc.order_status != 'J'  --当前笔不拒绝
   and o.dt = '${p_date}'
   and o.product_user_type not in ('P','W');