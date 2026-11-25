CREATE TABLE IF NOT EXISTS datasettype (
    datasettypeid SERIAL PRIMARY KEY,
    name VARCHAR(255),
    description VARCHAR(255),
    metadatajson TEXT,
    datasettypename VARCHAR(60) NOT NULL DEFAULT 'main'
);
CREATE TABLE IF NOT EXISTS dataset (
    datasetid INTEGER PRIMARY KEY DEFAULT 0,
    name VARCHAR(255),
    description VARCHAR(255),
    approved VARCHAR(1) NOT NULL DEFAULT 'N',
    datasettypeid INTEGER,
    observationcount INTEGER NOT NULL DEFAULT 0,
    invalid SMALLINT DEFAULT 0
);
CREATE TABLE IF NOT EXISTS variable_dependencies (
    dependencies_id SERIAL PRIMARY KEY,
    project_id INTEGER,
    dependencies_json TEXT,
    datasettypename VARCHAR(60) NOT NULL DEFAULT 'main'
);
CREATE TABLE IF NOT EXISTS variable_set (
    variablesetid SERIAL PRIMARY KEY,
    variablesetjson TEXT,
    project_id INTEGER,
    version INTEGER NOT NULL,
    datasettypename VARCHAR(60) NOT NULL DEFAULT 'main'
);
CREATE TABLE IF NOT EXISTS mutex (
    project_id INTEGER PRIMARY KEY,
    version INTEGER NOT NULL,
    mutex_json TEXT NULL,
    expires_at TIMESTAMP
);
CREATE TABLE IF NOT EXISTS variablegroup (
    variablegroupid SERIAL PRIMARY KEY,
    projectid INTEGER,
    variablegroupjson TEXT,
    datasettypename VARCHAR(60) NOT NULL DEFAULT 'main'
);
CREATE TABLE IF NOT EXISTS variable_and_group_order (
    order_id SERIAL PRIMARY KEY,
    datasetid INTEGER NOT NULL,
    orderjson TEXT,
    datasettypename VARCHAR(60) NOT NULL DEFAULT 'main'
);
CREATE TABLE IF NOT EXISTS custom_mapping (
    mapping_id SERIAL PRIMARY KEY,
    mapping_json TEXT,
    project_id INTEGER,
    version INTEGER NOT NULL,
    datasettypename VARCHAR(60) NOT NULL DEFAULT 'main'
);
CREATE TABLE IF NOT EXISTS user_field_names (fields_json JSONB, project_id INTEGER);
CREATE TABLE IF NOT EXISTS async_transactions (
    transaction_id SERIAL PRIMARY KEY,
    projectid BIGINT NOT NULL,
    progress_percentage BIGINT NOT NULL,
    is_successful SMALLINT DEFAULT 0,
    response_json TEXT,
    createdbyuser VARCHAR(100) NOT NULL,
    createdtimestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    deadlinetimestamp TIMESTAMP DEFAULT NULL,
    info JSON DEFAULT NULL
);
CREATE TABLE IF NOT EXISTS file_metadata (
    entry_json JSONB,
    entry_id VARCHAR(32) PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS surveys (
    id UUID PRIMARY KEY,
    survey_name TEXT NOT NULL,
    pin_hash TEXT NOT NULL,
    pin_salt TEXT NOT NULL,
    completed BOOLEAN NOT NULL DEFAULT FALSE,
    project_id INTEGER NOT NULL,
    form_id INTEGER NOT NULL,
    entry_id TEXT,
    series_name TEXT,
    survey_response_entry_id TEXT,
    created_by TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMP WITH TIME ZONE,
    expires_at TIMESTAMP WITH TIME ZONE,
    attempts_remaining INTEGER NOT NULL DEFAULT 10
);
CREATE TABLE IF NOT EXISTS cognito_auth_events (
  "id" bigserial,
  "username" text,
  "event_type" text,
  "event_timestamp" timestamp,
  "created_at" timestamp
);
CREATE TABLE IF NOT EXISTS cognito_users (
  "username" text,
  "email" text,
  "phone_number" text,
  "user_status" text,
  "enabled" boolean,
  "last_non_federated_login" timestamp,
  "user_created_at" timestamp,
  "user_last_modified_at" timestamp,
  "updated_at" timestamp,
  "created_at" timestamp
);
CREATE TABLE IF NOT EXISTS collaborator_history (
  "userid" text,
  "projectid" bigint,
  "role" text,
  "access_entries_all_write" boolean,
  "access_entries_all_read" boolean,
  "access_entries_ownonly_write" boolean,
  "access_entries_ownonly_read" boolean,
  "access_variables_write" boolean,
  "access_variables_read" boolean,
  "access_project_write" boolean,
  "access_project_read" boolean,
  "access_export" boolean,
  "access_entries_org_write" boolean,
  "access_entries_org_read" boolean,
  "access_analysis_all" boolean,
  "access_analysis_org" boolean,
  "access_analysis_ownonly" boolean,
  "access_entries_singleentry_write" boolean,
  "access_entries_singleentry_write_entryid" text,
  "access_variables_personal" boolean,
  "access_statuses" jsonb,
  "projectrole_id" integer,
  "access_module_projectdesign" boolean,
  "access_module_collaborators" boolean,
  "access_entries_all_delete" boolean,
  "access_entries_ownonly_delete" boolean,
  "access_entries_org_delete" boolean,
  "project_org_id" bigint,
  "changedby" text,
  "changed_at" timestamp,
  "changedaction" text,
  "auditid" bigserial
);
CREATE TABLE IF NOT EXISTS dashboard (
  "dashboard_id" bigserial,
  "project_id" bigint,
  "user_id" text,
  "type" text,
  "label" text,
  "description" text,
  "permissions" jsonb
);
CREATE TABLE IF NOT EXISTS dashboard_card (
  "dashboard_card_id" bigserial,
  "user_id" text,
  "dashboard_card_template_id" bigint,
  "dashboard_id" bigint,
  "label" text,
  "size" jsonb,
  "layout" jsonb,
  "filter_params" jsonb,
  "created_timestamp" timestamp,
  "created_by" text,
  "modified_timestamp" timestamp,
  "modified_by" text
);
CREATE TABLE IF NOT EXISTS dashboard_card_template (
  "dashboard_card_template_id" bigserial,
  "type" text,
  "source" text,
  "filter_params" jsonb
);
CREATE TABLE IF NOT EXISTS datasetentry (
  "datasetentryid" bigserial,
  "observationdate_depr" text,
  "datasetid" integer,
  "originalid" text,
  "deceasedatfollowup_depr" text,
  "operationdate_depr" date,
  "followupdate_depr" date,
  "age_depr" integer,
  "gender_depr" text
);
CREATE TABLE IF NOT EXISTS datasetentrycolontumordynamic (
  "datasetentrycolontumordynamicid" integer,
  "nstage" text,
  "tumorlocation" text
);
CREATE TABLE IF NOT EXISTS datasetentrymutation (
  "datasetentryid" integer,
  "mutation" text,
  "resectionmargin" text,
  "survivalstate" text,
  "rfa" text,
  "overallsurvivaltimedays" integer
);
CREATE TABLE IF NOT EXISTS datasettype_copy (
  "datasettypeid" integer,
  "name" text,
  "description" text,
  "metadatajson" text
);
CREATE TABLE IF NOT EXISTS domain (
  "name" text
);
CREATE TABLE IF NOT EXISTS ext_auth_org_mapping (
  "country" text,
  "role_mapping_id" bigint,
  "project_group_mapping_id" bigint,
  "organization_id" bigint
);
CREATE TABLE IF NOT EXISTS ext_auth_project_group_mapping (
  "id" bigserial,
  "external_project_group_id" integer,
  "external_project_group_name" text,
  "internal_project_org_id" bigint
);
CREATE TABLE IF NOT EXISTS ext_auth_role_mapping (
  "id" bigserial,
  "external_role_id" text,
  "internal_role_id" integer
);
CREATE TABLE IF NOT EXISTS jadbio_project_id (
  "ledidi_project_id" bigint,
  "jadbio_project_id" text
);
CREATE TABLE IF NOT EXISTS licence_limitation (
  "licencelimitationid" bigserial,
  "licencemodelid" bigint,
  "numericlimit" integer,
  "limitationtype" text
);
CREATE TABLE IF NOT EXISTS licence_model (
  "licencemodelid" bigserial,
  "licencemodelname" text,
  "licencemodellabel" text
);
CREATE TABLE IF NOT EXISTS notification (
  "is_read" boolean,
  "notification_type" text,
  "tag_label" text,
  "notification_timestamp" timestamp,
  "user_id" text,
  "action_state" text,
  "body_json" jsonb,
  "id" bigserial
);
CREATE TABLE IF NOT EXISTS notification_settings_default_templates (
  "service_type" text,
  "notification_settings" jsonb
);
CREATE TABLE IF NOT EXISTS opted_out_email_address (
  "email_address" text,
  "opted_out_on" date
);
CREATE TABLE IF NOT EXISTS org_domain_relation (
  "domain_name" text,
  "country" text,
  "is_whitelisted" boolean,
  "organizationgroup_id" bigint
);
CREATE TABLE IF NOT EXISTS org_roletemplate_relation (
  "org_roletemplate_relation_id" bigserial,
  "organization" text,
  "roletemplate_id" integer
);
CREATE TABLE IF NOT EXISTS organization (
  "organizationid" bigserial,
  "organizationname" text
);
CREATE TABLE IF NOT EXISTS organizationgroup (
  "name" text,
  "subscription_id" text,
  "country" text,
  "id" bigserial,
  "parent_id" bigint,
  "customer_id" text,
  "access_export_delegation" boolean,
  "access_invite_external" boolean
);
CREATE TABLE IF NOT EXISTS organizationgroup_role (
  "organizationgroup_role_id" bigserial,
  "role_type" text,
  "add_user" boolean,
  "edit_user" boolean,
  "reset_password" boolean,
  "deactivate_user" boolean,
  "reactivate_user" boolean,
  "view_project" boolean,
  "transfer_ownership" boolean,
  "create_enterprise_roles" boolean,
  "role_name" text,
  "role_description" text,
  "organizationgroup_id" bigint
);
CREATE TABLE IF NOT EXISTS organizationgroup_user_relation (
  "user_id" text,
  "user_role" text,
  "organizationgroup_role_id" bigint,
  "organizationgroup_id" bigint
);
CREATE TABLE IF NOT EXISTS patient (
  "patientautoid" bigserial,
  "patientgivenid" text,
  "firstname" text,
  "lastname" text,
  "emailaddress" text,
  "phonecountrycode" text,
  "phonenumber" text,
  "active" boolean,
  "pinbysms" boolean
);
CREATE TABLE IF NOT EXISTS patient_proms_distribution_setup_relation (
  "patientid" bigint,
  "proms_distribution_setupid" bigint,
  "patient_distribution_start_time" timestamp
);
CREATE TABLE IF NOT EXISTS project (
  "projectid" bigserial,
  "status" text,
  "projectname" text,
  "projectsubtitle" text,
  "description" text,
  "slidefolderurl" text,
  "usergroup" text,
  "lastmodifieduser" text,
  "lastmodifiedtimestamp" timestamp,
  "usergroupid" bigint,
  "givenprojectnumber" text,
  "createdbyuser" text,
  "projecttype" text,
  "enddate" date,
  "fileidsjson" text,
  "delete_timestamp" timestamp,
  "project_owner_access_entries_all_transfer_ownership" boolean,
  "created_at" timestamp,
  "updated_at" timestamp
);
CREATE TABLE IF NOT EXISTS project_enabled_subscription_addon (
  "project_id" bigint,
  "subscription_addon_id" bigint
);
CREATE TABLE IF NOT EXISTS project_metadata (
  "metadata_definition_id" bigint,
  "project_id" bigint,
  "metadata" jsonb
);
CREATE TABLE IF NOT EXISTS project_metadata_definition (
  "metadata_definition_id" bigserial,
  "name" text,
  "description" text,
  "definition" jsonb,
  "subscription_id" text
);
CREATE TABLE IF NOT EXISTS project_organization (
  "project_org_id" bigserial,
  "project_id" bigint,
  "org_name" text,
  "is_default" smallint,
  "sort_index" smallint
);
CREATE TABLE IF NOT EXISTS project_roletemplate_relation (
  "project_roletemplate_relation_id" bigserial,
  "project_id" bigint,
  "roletemplate_id" integer
);
CREATE TABLE IF NOT EXISTS project_usersubgroup_relation (
  "projectid" bigint,
  "usersubgroupid" bigint,
  "usergroupid" bigint
);
CREATE TABLE IF NOT EXISTS projectfile (
  "projectfileid" bigserial,
  "projectid" bigint,
  "filename" text,
  "description" text,
  "s3url" text,
  "owneruserid" text
);
CREATE TABLE IF NOT EXISTS projectrole (
  "projectrole_id" bigserial,
  "projectid" bigint,
  "projectrole_name" text,
  "projectrole_description" text,
  "access_entries_all_write" boolean,
  "access_entries_all_read" boolean,
  "access_entries_ownonly_write" boolean,
  "access_entries_ownonly_read" boolean,
  "access_variables_write" boolean,
  "access_variables_read" boolean,
  "access_project_write" boolean,
  "access_project_read" boolean,
  "access_export" boolean,
  "access_entries_org_write" boolean,
  "access_entries_org_read" boolean,
  "access_analysis_all" boolean,
  "access_analysis_org" boolean,
  "access_analysis_ownonly" boolean,
  "access_variables_personal" boolean,
  "access_statuses" jsonb,
  "access_module_projectdesign" boolean,
  "access_module_collaborators" boolean,
  "created_from_roletemplate" integer,
  "access_entries_all_delete" boolean,
  "access_entries_ownonly_delete" boolean,
  "access_entries_org_delete" boolean
);
CREATE TABLE IF NOT EXISTS proms_distribution_individual_dispatch (
  "proms_distribution_individual_dispatch_entryid" bigserial,
  "proms_distribution_setup_entryid" bigint,
  "patientid" bigint,
  "patient_distribution_dispatched_time" timestamp,
  "patient_distribution_populatestart_time" timestamp,
  "patient_distribution_completed_time" timestamp,
  "projectid" bigint,
  "patient_distribution_planned_dispatch_time" timestamp,
  "dataentryid" text,
  "username" text,
  "sender_description" text,
  "formid" text,
  "centralize_entry_data" boolean
);
CREATE TABLE IF NOT EXISTS proms_distribution_setup (
  "proms_distribution_setupid" bigserial,
  "distributionname" text,
  "description" text,
  "projectid" bigint,
  "sender_description" text,
  "type" text,
  "centralize_entry_data" boolean
);
CREATE TABLE IF NOT EXISTS proms_distribution_setup_entry (
  "proms_distribution_setup_entryid" bigserial,
  "proms_distribution_setupid" bigint,
  "intervalunit" text,
  "intervalvalue" integer,
  "system_generated" boolean,
  "formid" text
);
CREATE TABLE IF NOT EXISTS proms_manual_distribution_setup (
  "proms_distribution_setupid" bigint,
  "global_start_date" timestamp
);
CREATE TABLE IF NOT EXISTS proms_manual_distribution_setup_entry (
  "proms_distribution_setup_entryid" bigint,
  "link" text,
  "time_to_send" timestamp
);
CREATE TABLE IF NOT EXISTS promsform (
  "formid" bigserial,
  "projectid" bigint,
  "formjson" text,
  "is_active" boolean,
  "datasettypename" text
);
CREATE TABLE IF NOT EXISTS report (
  "reportid" bigserial,
  "reportname" text,
  "audience" text,
  "description" text,
  "reporttype" text,
  "snapshotid" bigint,
  "projectid" bigint,
  "status" text
);
CREATE TABLE IF NOT EXISTS reportexport (
  "reportexportid" bigserial,
  "reportid" bigint,
  "reportexporttype" text
);
CREATE TABLE IF NOT EXISTS reportlayout (
  "reportlayoutid" bigserial,
  "reportid" bigint,
  "snapshotid" bigint,
  "reportlayoutjson" text
);
CREATE TABLE IF NOT EXISTS roletemplate (
  "roletemplate_id" bigserial,
  "access_public_template" boolean,
  "role_name" text,
  "role_description" text,
  "role_creator_username" text,
  "access_entries_all_write" boolean,
  "access_entries_all_read" boolean,
  "access_entries_ownonly_write" boolean,
  "access_entries_ownonly_read" boolean,
  "access_variables_write" boolean,
  "access_variables_read" boolean,
  "access_project_write" boolean,
  "access_project_read" boolean,
  "access_export" boolean,
  "access_entries_org_write" boolean,
  "access_entries_org_read" boolean,
  "access_analysis_all" boolean,
  "access_analysis_org" boolean,
  "access_analysis_ownonly" boolean,
  "access_variables_personal" boolean,
  "access_statuses" jsonb,
  "access_module_projectdesign" boolean,
  "access_module_collaborators" boolean,
  "access_entries_all_delete" boolean,
  "access_entries_ownonly_delete" boolean,
  "access_entries_org_delete" boolean
);
CREATE TABLE IF NOT EXISTS snapshot (
  "snapshotid" bigserial,
  "projectid" bigint,
  "datasetid" bigint,
  "snapshotjson" text,
  "snaptimestamp" timestamp,
  "snapname" text,
  "status" text
);
CREATE TABLE IF NOT EXISTS subscription (
  "subscription_id" text
);
CREATE TABLE IF NOT EXISTS subscription_addon (
  "id" bigserial,
  "code" text
);
CREATE TABLE IF NOT EXISTS subscription_api_key (
  "api_key" text,
  "subscription_id" text,
  "update_timestamp" timestamp,
  "updated_by" text
);
CREATE TABLE IF NOT EXISTS subscription_user_relation (
  "subscription_id" text,
  "user_id" text,
  "owner_flag" boolean,
  "status" text
);
CREATE TABLE IF NOT EXISTS user_project_notification_settings (
  "user_id" text,
  "project_id" bigint,
  "notification_settings" jsonb
);
CREATE TABLE IF NOT EXISTS user_project_organization_relation (
  "projectid" bigint,
  "userid" text,
  "project_org_id" bigint
);
CREATE TABLE IF NOT EXISTS user_project_relation (
  "userid" text,
  "projectid" bigint,
  "role" text,
  "access_entries_all_write" boolean,
  "access_entries_all_read" boolean,
  "access_entries_ownonly_write" boolean,
  "access_entries_ownonly_read" boolean,
  "access_variables_write" boolean,
  "access_variables_read" boolean,
  "access_project_write" boolean,
  "access_project_read" boolean,
  "access_export" boolean,
  "access_entries_org_write" boolean,
  "access_entries_org_read" boolean,
  "access_analysis_all" boolean,
  "access_analysis_org" boolean,
  "access_analysis_ownonly" boolean,
  "access_entries_singleentry_write" boolean,
  "access_entries_singleentry_write_entryid" text,
  "access_variables_personal" boolean,
  "access_statuses" jsonb,
  "projectrole_id" integer,
  "access_module_projectdesign" boolean,
  "access_module_collaborators" boolean,
  "access_entries_all_delete" boolean,
  "access_entries_ownonly_delete" boolean,
  "access_entries_org_delete" boolean
);
CREATE TABLE IF NOT EXISTS user_roletemplate_relation (
  "user_roletemplate_relation_id" bigserial,
  "username" text,
  "roletemplate_id" integer
);
CREATE TABLE IF NOT EXISTS user_subscription_addon_relation (
  "user_id" text,
  "subscription_addon_id" bigint,
  "is_enabled" boolean
);
CREATE TABLE IF NOT EXISTS user_usergroup_relation (
  "userid" text,
  "usergroupid" bigint,
  "userrole" text
);
CREATE TABLE IF NOT EXISTS user_usersubgroup_relation (
  "userid" text,
  "usersubgroupid" bigint,
  "usergroupid" bigint
);
CREATE TABLE IF NOT EXISTS userdetails (
  "userid" text,
  "userfirstname" text,
  "usersirname" text,
  "phonenumber" text,
  "address" text,
  "status" text,
  "emailaddress" text,
  "imageurl" text,
  "userrole" text,
  "preference_chosenlanguagecode" text,
  "jobposition" text,
  "department" text,
  "organization" text,
  "city" text,
  "countrycode" text,
  "licencemodelid" bigint,
  "licencemodelname" text,
  "invitesent" boolean,
  "timedateformat" text,
  "cognito_user_id" text,
  "created_at" timestamp,
  "updated_at" timestamp
);
CREATE TABLE IF NOT EXISTS usergroup (
  "usergroupname" text,
  "usergroupid" bigserial
);
CREATE TABLE IF NOT EXISTS users (
  "id" integer
);
CREATE TABLE IF NOT EXISTS usersubgroup (
  "usergroupid" bigint,
  "usersubgroupname" text,
  "usersubgroupid" bigserial
);
