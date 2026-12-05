-- Generated 2026-11-11 by: alembic upgrade head (0001..0024) on throwaway local postgres:16.4, then pg_dump --schema-only --no-owner --no-privileges.
-- Schema as defined by migrations; NOT verified against production.
--
-- PostgreSQL database dump
--

-- Dumped from database version 16.4 (Debian 16.4-1.pgdg120+2)
-- Dumped by pg_dump version 16.4 (Debian 16.4-1.pgdg120+2)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: academic_term; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.academic_term (
    term_id uuid NOT NULL,
    name character varying NOT NULL,
    start_date date NOT NULL,
    end_date date NOT NULL,
    program_id uuid NOT NULL,
    term_type character varying NOT NULL
);


--
-- Name: alembic_version; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.alembic_version (
    version_num character varying(32) NOT NULL
);


--
-- Name: attendance; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.attendance (
    conducted_class_id uuid NOT NULL,
    student_id uuid NOT NULL,
    status character varying NOT NULL,
    notes character varying
);


--
-- Name: book_fee; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.book_fee (
    book_fee_id uuid NOT NULL,
    student_id uuid NOT NULL,
    program_id uuid NOT NULL,
    amount_in_cents integer NOT NULL,
    status character varying DEFAULT 'PENDING'::character varying NOT NULL,
    stripe_checkout_session_id character varying,
    stripe_payment_intent_id character varying,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    last_payment_failure_reason character varying
);


--
-- Name: cancellation_request; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.cancellation_request (
    cancellation_request_id uuid NOT NULL,
    enrollment_id uuid NOT NULL,
    parent_id uuid NOT NULL,
    status character varying DEFAULT 'PENDING'::character varying NOT NULL,
    reason character varying,
    requested_at timestamp with time zone NOT NULL,
    processed_at timestamp with time zone,
    processed_by character varying
);


--
-- Name: classroom; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.classroom (
    classroom_id uuid NOT NULL,
    name character varying NOT NULL,
    capacity integer NOT NULL,
    teacher_id uuid,
    substitute_teacher_id uuid,
    schedule_id uuid NOT NULL,
    min_age integer,
    max_age integer,
    program_id uuid NOT NULL
);


--
-- Name: conducted_classes; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.conducted_classes (
    conducted_class_id uuid NOT NULL,
    classroom_id uuid NOT NULL,
    substitute_teacher_id uuid,
    class_date timestamp without time zone NOT NULL,
    lesson_summary character varying,
    homework_s3_url character varying
);


--
-- Name: enrollment; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.enrollment (
    enrollment_id uuid NOT NULL,
    student_id uuid NOT NULL,
    classroom_id uuid NOT NULL,
    enrollment_status character varying NOT NULL,
    enrolled_at date NOT NULL,
    program_id uuid NOT NULL
);


--
-- Name: financial_aid_application; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.financial_aid_application (
    financial_aid_application_id uuid NOT NULL,
    s3_folder_url character varying,
    discount_percent_granted integer,
    status character varying DEFAULT 'SUBMITTED'::character varying NOT NULL,
    parent_id uuid NOT NULL
);


--
-- Name: parent; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.parent (
    parent_id uuid NOT NULL,
    spouse_parent_id uuid,
    email character varying NOT NULL,
    spouse_email character varying,
    spouse_name character varying,
    spouse_phone_number character varying
);


--
-- Name: pending_subscription; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pending_subscription (
    pending_subscription_id uuid NOT NULL,
    application_id uuid NOT NULL,
    enrollment_id uuid NOT NULL,
    parent_id uuid NOT NULL,
    program_id uuid NOT NULL,
    stripe_payment_method_id character varying NOT NULL,
    created_at timestamp with time zone NOT NULL
);


--
-- Name: program; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.program (
    program_id uuid NOT NULL,
    type character varying NOT NULL,
    weekend_days character varying,
    price_in_cents integer NOT NULL,
    max_classes integer NOT NULL,
    start_year integer NOT NULL,
    end_year integer NOT NULL,
    book_fee_in_cents integer DEFAULT 0 NOT NULL,
    stripe_price_id character varying
);


--
-- Name: schedule; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.schedule (
    schedule_id uuid NOT NULL,
    start_time time without time zone NOT NULL,
    end_time time without time zone NOT NULL,
    days_of_week character varying NOT NULL
);


--
-- Name: school_system_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.school_system_settings (
    setting_key character varying NOT NULL,
    setting_value character varying NOT NULL,
    description character varying
);


--
-- Name: student; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.student (
    student_id uuid NOT NULL,
    first_name character varying NOT NULL,
    last_name character varying NOT NULL,
    date_of_birth date,
    gender boolean,
    medical_notes character varying,
    profile_pic_url character varying,
    preferred_lang character varying,
    special_care_options character varying,
    memorized_3_juz boolean DEFAULT false NOT NULL
);


--
-- Name: student_application; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.student_application (
    application_id uuid NOT NULL,
    parent_id uuid NOT NULL,
    student_id uuid NOT NULL,
    application_type character varying NOT NULL,
    status character varying NOT NULL,
    assessment_taker_teacher_id uuid,
    passed_assessment boolean,
    payment_method_validated boolean DEFAULT false NOT NULL,
    consented boolean DEFAULT false NOT NULL,
    discount_percent_applied integer,
    notes character varying,
    created_at timestamp without time zone NOT NULL,
    submitted_at timestamp without time zone,
    program_id uuid NOT NULL,
    financial_aid_application_id uuid,
    stripe_payment_method_id character varying,
    book_fee_exempt boolean DEFAULT false NOT NULL,
    teacher_assessment_complete boolean DEFAULT false NOT NULL,
    teacher_assessment_notes character varying,
    photo_consented boolean DEFAULT false NOT NULL,
    book_fee_exempt_manually_set boolean DEFAULT false NOT NULL
);


--
-- Name: student_parent; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.student_parent (
    student_id uuid NOT NULL,
    parent_id uuid NOT NULL,
    relationship_type character varying NOT NULL
);


--
-- Name: subscription; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.subscription (
    stripe_sub_id character varying NOT NULL,
    parent_id uuid NOT NULL,
    enrollment_id uuid NOT NULL,
    status character varying NOT NULL,
    last_payment_date date,
    next_payment_date date,
    billing_cycle character varying NOT NULL,
    discount_applied_percent integer
);


--
-- Name: teacher; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.teacher (
    teacher_id uuid NOT NULL,
    joined_at timestamp without time zone NOT NULL,
    email character varying NOT NULL,
    is_active boolean DEFAULT true NOT NULL
);


--
-- Name: waitlist_entry; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.waitlist_entry (
    waitlist_entry_id uuid NOT NULL,
    application_id uuid NOT NULL,
    student_id uuid NOT NULL,
    program_id uuid NOT NULL,
    status character varying DEFAULT 'WAITING'::character varying NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);


--
-- Name: academic_term academic_term_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_term
    ADD CONSTRAINT academic_term_pkey PRIMARY KEY (term_id);


--
-- Name: alembic_version alembic_version_pkc; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.alembic_version
    ADD CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num);


--
-- Name: attendance attendance_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_pkey PRIMARY KEY (conducted_class_id, student_id);


--
-- Name: book_fee book_fee_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.book_fee
    ADD CONSTRAINT book_fee_pkey PRIMARY KEY (book_fee_id);


--
-- Name: cancellation_request cancellation_request_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cancellation_request
    ADD CONSTRAINT cancellation_request_pkey PRIMARY KEY (cancellation_request_id);


--
-- Name: classroom classroom_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.classroom
    ADD CONSTRAINT classroom_pkey PRIMARY KEY (classroom_id);


--
-- Name: conducted_classes conducted_classes_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conducted_classes
    ADD CONSTRAINT conducted_classes_pkey PRIMARY KEY (conducted_class_id);


--
-- Name: enrollment enrollment_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.enrollment
    ADD CONSTRAINT enrollment_pkey PRIMARY KEY (enrollment_id);


--
-- Name: financial_aid_application financial_aid_application_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.financial_aid_application
    ADD CONSTRAINT financial_aid_application_pkey PRIMARY KEY (financial_aid_application_id);


--
-- Name: parent parent_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parent
    ADD CONSTRAINT parent_email_key UNIQUE (email);


--
-- Name: parent parent_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parent
    ADD CONSTRAINT parent_pkey PRIMARY KEY (parent_id);


--
-- Name: pending_subscription pending_subscription_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pending_subscription
    ADD CONSTRAINT pending_subscription_pkey PRIMARY KEY (pending_subscription_id);


--
-- Name: program program_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.program
    ADD CONSTRAINT program_pkey PRIMARY KEY (program_id);


--
-- Name: schedule schedule_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.schedule
    ADD CONSTRAINT schedule_pkey PRIMARY KEY (schedule_id);


--
-- Name: school_system_settings school_system_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.school_system_settings
    ADD CONSTRAINT school_system_settings_pkey PRIMARY KEY (setting_key);


--
-- Name: student_application student_application_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_application
    ADD CONSTRAINT student_application_pkey PRIMARY KEY (application_id);


--
-- Name: student_parent student_parent_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_parent
    ADD CONSTRAINT student_parent_pkey PRIMARY KEY (student_id, parent_id);


--
-- Name: student student_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student
    ADD CONSTRAINT student_pkey PRIMARY KEY (student_id);


--
-- Name: subscription subscription_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscription
    ADD CONSTRAINT subscription_pkey PRIMARY KEY (stripe_sub_id);


--
-- Name: teacher teacher_email_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teacher
    ADD CONSTRAINT teacher_email_key UNIQUE (email);


--
-- Name: teacher teacher_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.teacher
    ADD CONSTRAINT teacher_pkey PRIMARY KEY (teacher_id);


--
-- Name: book_fee uq_book_fee_student_program; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.book_fee
    ADD CONSTRAINT uq_book_fee_student_program UNIQUE (student_id, program_id);


--
-- Name: waitlist_entry waitlist_entry_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.waitlist_entry
    ADD CONSTRAINT waitlist_entry_pkey PRIMARY KEY (waitlist_entry_id);


--
-- Name: enrollment_student_program_active_uq; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX enrollment_student_program_active_uq ON public.enrollment USING btree (student_id, program_id) WHERE ((enrollment_status)::text <> 'DROPPED'::text);


--
-- Name: ix_waitlist_entry_program_id_status; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX ix_waitlist_entry_program_id_status ON public.waitlist_entry USING btree (program_id, status);


--
-- Name: academic_term academic_term_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.academic_term
    ADD CONSTRAINT academic_term_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.program(program_id);


--
-- Name: attendance attendance_conducted_class_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_conducted_class_id_fkey FOREIGN KEY (conducted_class_id) REFERENCES public.conducted_classes(conducted_class_id);


--
-- Name: attendance attendance_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.attendance
    ADD CONSTRAINT attendance_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student(student_id);


--
-- Name: book_fee book_fee_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.book_fee
    ADD CONSTRAINT book_fee_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.program(program_id);


--
-- Name: book_fee book_fee_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.book_fee
    ADD CONSTRAINT book_fee_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student(student_id);


--
-- Name: cancellation_request cancellation_request_enrollment_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cancellation_request
    ADD CONSTRAINT cancellation_request_enrollment_id_fkey FOREIGN KEY (enrollment_id) REFERENCES public.enrollment(enrollment_id);


--
-- Name: cancellation_request cancellation_request_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.cancellation_request
    ADD CONSTRAINT cancellation_request_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.parent(parent_id);


--
-- Name: classroom classroom_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.classroom
    ADD CONSTRAINT classroom_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.program(program_id);


--
-- Name: classroom classroom_schedule_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.classroom
    ADD CONSTRAINT classroom_schedule_id_fkey FOREIGN KEY (schedule_id) REFERENCES public.schedule(schedule_id);


--
-- Name: classroom classroom_substitute_teacher_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.classroom
    ADD CONSTRAINT classroom_substitute_teacher_id_fkey FOREIGN KEY (substitute_teacher_id) REFERENCES public.teacher(teacher_id);


--
-- Name: classroom classroom_teacher_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.classroom
    ADD CONSTRAINT classroom_teacher_id_fkey FOREIGN KEY (teacher_id) REFERENCES public.teacher(teacher_id);


--
-- Name: conducted_classes conducted_classes_classroom_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conducted_classes
    ADD CONSTRAINT conducted_classes_classroom_id_fkey FOREIGN KEY (classroom_id) REFERENCES public.classroom(classroom_id);


--
-- Name: conducted_classes conducted_classes_substitute_teacher_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.conducted_classes
    ADD CONSTRAINT conducted_classes_substitute_teacher_id_fkey FOREIGN KEY (substitute_teacher_id) REFERENCES public.teacher(teacher_id);


--
-- Name: enrollment enrollment_classroom_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.enrollment
    ADD CONSTRAINT enrollment_classroom_id_fkey FOREIGN KEY (classroom_id) REFERENCES public.classroom(classroom_id);


--
-- Name: enrollment enrollment_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.enrollment
    ADD CONSTRAINT enrollment_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.program(program_id);


--
-- Name: enrollment enrollment_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.enrollment
    ADD CONSTRAINT enrollment_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student(student_id);


--
-- Name: financial_aid_application financial_aid_application_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.financial_aid_application
    ADD CONSTRAINT financial_aid_application_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.parent(parent_id);


--
-- Name: parent parent_spouse_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.parent
    ADD CONSTRAINT parent_spouse_parent_id_fkey FOREIGN KEY (spouse_parent_id) REFERENCES public.parent(parent_id);


--
-- Name: pending_subscription pending_subscription_application_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pending_subscription
    ADD CONSTRAINT pending_subscription_application_id_fkey FOREIGN KEY (application_id) REFERENCES public.student_application(application_id);


--
-- Name: pending_subscription pending_subscription_enrollment_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pending_subscription
    ADD CONSTRAINT pending_subscription_enrollment_id_fkey FOREIGN KEY (enrollment_id) REFERENCES public.enrollment(enrollment_id);


--
-- Name: pending_subscription pending_subscription_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pending_subscription
    ADD CONSTRAINT pending_subscription_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.parent(parent_id);


--
-- Name: pending_subscription pending_subscription_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pending_subscription
    ADD CONSTRAINT pending_subscription_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.program(program_id);


--
-- Name: student_application student_application_assessment_taker_teacher_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_application
    ADD CONSTRAINT student_application_assessment_taker_teacher_id_fkey FOREIGN KEY (assessment_taker_teacher_id) REFERENCES public.teacher(teacher_id);


--
-- Name: student_application student_application_financial_aid_application_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_application
    ADD CONSTRAINT student_application_financial_aid_application_id_fkey FOREIGN KEY (financial_aid_application_id) REFERENCES public.financial_aid_application(financial_aid_application_id);


--
-- Name: student_application student_application_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_application
    ADD CONSTRAINT student_application_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.parent(parent_id);


--
-- Name: student_application student_application_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_application
    ADD CONSTRAINT student_application_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.program(program_id);


--
-- Name: student_application student_application_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_application
    ADD CONSTRAINT student_application_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student(student_id);


--
-- Name: student_parent student_parent_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_parent
    ADD CONSTRAINT student_parent_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.parent(parent_id);


--
-- Name: student_parent student_parent_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.student_parent
    ADD CONSTRAINT student_parent_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student(student_id);


--
-- Name: subscription subscription_enrollment_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscription
    ADD CONSTRAINT subscription_enrollment_id_fkey FOREIGN KEY (enrollment_id) REFERENCES public.enrollment(enrollment_id);


--
-- Name: subscription subscription_parent_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.subscription
    ADD CONSTRAINT subscription_parent_id_fkey FOREIGN KEY (parent_id) REFERENCES public.parent(parent_id);


--
-- Name: waitlist_entry waitlist_entry_application_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.waitlist_entry
    ADD CONSTRAINT waitlist_entry_application_id_fkey FOREIGN KEY (application_id) REFERENCES public.student_application(application_id);


--
-- Name: waitlist_entry waitlist_entry_program_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.waitlist_entry
    ADD CONSTRAINT waitlist_entry_program_id_fkey FOREIGN KEY (program_id) REFERENCES public.program(program_id);


--
-- Name: waitlist_entry waitlist_entry_student_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.waitlist_entry
    ADD CONSTRAINT waitlist_entry_student_id_fkey FOREIGN KEY (student_id) REFERENCES public.student(student_id);


--
-- PostgreSQL database dump complete
--

